// Kullanım: node render.js <kitapcik.html> <cikti_dizini>
const { chromium } = require('playwright-core');
const { execFileSync } = require('child_process');
const path = require('path');
const fs = require('fs');

const [htmlPath, outDir] = process.argv.slice(2);
const LABEL = process.argv[4] || 'GYS · Bilgisayar Mühendisliği — Konu Özetleri';
const FOOTER = `<div style="width:100%;font-family:Inter,sans-serif;font-size:7.5pt;color:#7a8394;padding:0 19mm;display:flex;justify-content:space-between;">
  <span style="flex:1">${LABEL}</span><span style="flex:1;text-align:center;color:#1f3a5f;font-weight:600">↑ İçindekilere dön</span><span style="flex:1;text-align:right"><span class="pageNumber"></span></span></div>`;

(async () => {
  const browser = await chromium.launch({ executablePath: '/opt/pw-browsers/chromium' });
  const page = await browser.newPage();
  await page.goto('file://' + path.resolve(htmlPath));
  await page.waitForFunction(() => document.body.dataset.ready === '1');
  await page.evaluate(() => document.fonts.ready);
  const errs = await page.evaluate(() => document.querySelectorAll('.tex-err').length);
  console.log('tex errors:', errs);

  // ---- cover
  await page.addStyleTag({ content: 'body > :not(.cover){display:none !important}' , });
  await page.pdf({ path: path.join(outDir, 'cover.pdf'), format: 'A4', printBackground: true, preferCSSPageSize: true });
  await page.evaluate(() => { const s = document.querySelectorAll('style'); s[s.length - 1].remove(); });

  // ---- body pass 1 with markers
  await page.addStyleTag({ content: '.cover{display:none !important}' });
  const ids = await page.evaluate(() => {
    const out = [];
    document.querySelectorAll('main [id]').forEach(el => {
      const m = document.createElement('span');
      m.className = 'pgmark';
      m.textContent = '@@' + el.id + '@@';
      el.prepend(m);
      out.push(el.id);
    });
    return out;
  });
  const pdfOpts = {
    format: 'A4', printBackground: true, preferCSSPageSize: true,
    displayHeaderFooter: true, headerTemplate: '<span></span>', footerTemplate: FOOTER,
    outline: true, tagged: true,
  };
  const pass1 = path.join(outDir, 'pass1.pdf');
  await page.pdf({ ...pdfOpts, path: pass1 });
  const txt = execFileSync('pdftotext', ['-layout', pass1, '-']).toString();
  const pages = txt.split('\f');
  const map = {};
  pages.forEach((p, idx) => {
    for (const m of p.matchAll(/@@([\w-]+)@@/g)) if (!(m[1] in map)) map[m[1]] = idx + 1;
  });
  const missing = ids.filter(id => !(id in map));
  console.log('pages:', pages.length - 1, 'located:', Object.keys(map).length, 'missing:', missing.join(','));

  // ---- fill toc, remove markers, final pass
  await page.evaluate(map => {
    document.querySelectorAll('.toc-pg').forEach(el => { el.textContent = map[el.dataset.ref] || ''; });
    document.querySelectorAll('.pgmark').forEach(el => el.remove());
  }, map);
  await page.pdf({ ...pdfOpts, path: path.join(outDir, 'body.pdf') });
  await browser.close();
})();
