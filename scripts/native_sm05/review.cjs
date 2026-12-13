const { chromium } = require(process.env.MINO_PW_HOME + "/node_modules/playwright");
const assert = require("node:assert/strict"),
  fs = require("node:fs");
(async () => {
  const b = await chromium.launch();
  try {
    const p = await b.newPage({ viewport: { width: 1250, height: 960 }, acceptDownloads: true });
    const reports = {},
      origin = process.argv[2];
    p.on("pageerror", (e) => console.log(e.message));
    p.on("response", async (r) => {
      if (!r.url().includes("/agents/testing")) return;
      const op = r.request().postDataJSON().op;
      if (r.status() != 200) console.log(op, r.status(), (await r.text()).slice(0, 300));
      if (op === "report" && r.ok()) {
        const t = (await r.json()).data;
        reports[t.run_id] = t;
      }
    });
    await p.route("**/*", (r) => {
      const u = new URL(r.request().url());
      return u.origin === origin && (r.request().resourceType() !== "script" || u.pathname === "/js/testing.js")
        ? r.continue()
        : r.abort();
    });
    await p.goto(origin + "/");
    await p.evaluate(() => document.getElementById("multi-agent-dialog").showModal());
    await p.locator("#btn-ma-testing").click({ timeout: 3500 });
    await p.locator("#mt-login input[name=username]").fill("fixtureowner");
    await p.locator("#mt-login input[type=password]").fill(process.env.FIXTURE_PASSWORD);
    await p.locator("#mt-login button").click();
    const report = p.locator("#mt-report");
    await p.getByText(/^运行 SM-05/).waitFor({ timeout: 5000 });
    const selected = () =>
      report
        .locator(".mt-row strong")
        .first()
        .textContent()
        .then((x) => x.split(" ")[0]);
    async function run(button) {
      const id = (await report.locator(".mt-row strong").count()) ? await selected() : "none";
      const [response] = await Promise.all([
        p.waitForResponse((r) => r.url().includes("/agents/testing") && r.request().postDataJSON().op === "start"),
        button.click(),
      ]);
      const body = response.request().postDataJSON(),
        endpoint = response.url();
      const created = (await response.json()).data.run_id;
      const replay = await p.request.post(endpoint, { data: body });
      assert.equal((await replay.json()).data.run_id, created);
      const post = (params) => p.request.post(endpoint, { data: { ...body, params } });
      assert.equal((await post({ ...body.params, binding: "0".repeat(64) })).status(), 409);
      assert.equal((await post({ ...body.params, script_path: "other.spec.ts" })).status(), 422);
      assert.equal(
        (
          await post({ ...body.params, client_request_id: "pending-" + created, parent_task_id: created })
        ).status(),
        409,
      );
      if (id !== "none") assert.equal((await post({ ...body.params, parent_task_id: "" })).status(), 409);
      console.log("Replay/changed binding/extra fields/live parent OK");
      await p.waitForFunction(
        (id) => {
          const el = document.querySelector("#mt-report .mt-row strong");
          return el && !el.textContent.startsWith(id) && el.textContent.includes("done");
        },
        id,
        { timeout: 55000 },
      );
      const rid = await selected();
      console.log("new", rid);
      assert((await report.innerText()).includes("Best Sellers"));
      assert.equal(reports[rid].cases[0].native_result.observations.zh.path, "/zh/workspace");
      await report.getByText("复跑此版本").waitFor({ timeout: 3500 });
      const t = reports[rid];
      assert(t.cases[0].sealed);
      assert(t.can_rerun);
      assert(t.cases[0].native_result.artifacts.length >= 4);
      assert.equal(rid, created);
      fs.writeFileSync(rid + ".json", JSON.stringify(t, null, 2));
      return t;
    }
    const a = await run(p.getByText(/^运行 SM-05/));
    await p.screenshot({ path: "ccg.png" });
    await p.setViewportSize({ width: 390, height: 844 });
    const c = await run(report.getByText("复跑此版本"));
    assert.equal(c.derived_from, a.run_id);
    assert.notEqual(c.cases[0].execution_unit_id, a.cases[0].execution_unit_id);
    assert.equal(c.revision, a.revision);
    await p.screenshot({ path: "ccg-mobile.png" });
    for (const key of c.cases[0].native_result.artifacts.map((a) => a.name)) {
      const [file] = await Promise.all([
        p.waitForEvent("download", { timeout: 40000 }),
        report.getByText("下载 " + key, { exact: true }).click(),
      ]);
      await file.saveAs(file.suggestedFilename());
      console.log(file.suggestedFilename(), fs.statSync(file.suggestedFilename()).size);
    }
    await report.getByText("原任务 " + a.run_id).click();
    await p.waitForFunction(
      (id) => document.querySelector("#mt-report .mt-row strong")?.textContent.startsWith(id),
      a.run_id,
    );
    assert.equal(Object.keys(reports).length, 2);
    console.log("backlink OK");
  } finally {
    await b.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
