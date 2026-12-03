(offset = 0) => {
  if (!Number.isSafeInteger(offset) || offset < 0) throw new Error('offset_invalid');
  const safe = value => String(value || '').replace(/[^\s@]+@[^\s@]+/g, '<identity-redacted>').slice(0, 48);
  const describe = el => ({
    tag: el.tagName.toLowerCase(), id: safe(el.id), role: safe(el.getAttribute('role')),
    classes: safe(el.className), type: safe(el.getAttribute('type')),
    visible: !!(el.getClientRects().length) && getComputedStyle(el).visibility !== 'hidden',
    disabled: el.matches(':disabled,[aria-disabled="true"]'),
    name: safe(el.getAttribute('aria-label'))
  });
  const nodes = [...document.querySelectorAll('form,input,button,a,[role="button"],[tabindex],[onclick]')];
  const page = nodes.slice(offset, offset + 1).map(el => {
    const ancestors = [];
    for (let p = el.parentElement; p && ancestors.length < 5; p = p.parentElement) {
      ancestors.push({tag: p.tagName.toLowerCase(), id: safe(p.id), classes: safe(p.className)});
    }
    return {...describe(el), ancestors};
  });
  return JSON.stringify({offset, next_offset: offset + page.length, total: nodes.length, nodes: page});
}
