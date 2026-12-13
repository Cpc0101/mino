import { expect, test } from '@playwright/test';

test('IOS-SETTINGS', async ({}, info) => {
  const endpoint = process.env.APPIUM_SESSION_URL;
  if (!endpoint) throw Error('A running Appium XCUITest session is required');
  const response = await fetch(endpoint + '/execute/sync', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ script: 'mobile: activeAppInfo', args: [] }),
    signal: AbortSignal.timeout(15000),
  });
  expect(response.ok, 'Appium activeAppInfo').toBeTruthy();
  const { value } = await response.json();
  await info.attach('foreground', {
    body: JSON.stringify({ bundleId: value.bundleId }), contentType: 'application/json',
  });
  expect(value.bundleId).toBe('com.apple.Preferences');
});
