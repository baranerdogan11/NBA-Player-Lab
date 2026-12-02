// The game timeline: the slider under the game flow and the step buttons in its heading read the score at every minute of
// game time, overtime too. Each minute's score is the play-by-play's (the last change of score at or before it), each
// period's last minute is the score by period, the scoreboard follows, and the slider's handle sits on the chart's cursor.
import {test, expect} from '@playwright/test';
import {DESKTOP, PHONE, prepare, settled, go, noSidewaysScroll} from './site.js';

const PSTART = p => p <= 5 ? 7200 * (p - 1) : 28800 + 3000 * (p - 5);
const scoreAt = (flow, ds) => { let s = [0, 0]; for (const p of flow) if (p[0] <= ds) s = p.slice(1); return s; };

async function openGame(page) {
  await page.goto('./?l#games/2026-10-21');
  await settled(page);
  const gid = await page.evaluate(() => document.querySelector('#gm-list a.card').dataset.gid);
  await go(page, `#game/${gid}`, () => !document.querySelector('#gm-flow-sec').hidden);
  return page.evaluate(id => fetch(`${META.base}games/${id}.json`).then(r => r.json()), gid);
}
const board = page => page.evaluate(() => [...document.querySelectorAll('#gm-board .score span')].map(x => +x.textContent)
  .concat(document.querySelector('#gm-board').classList.contains('at')));
const setMinute = (page, m) => page.$eval('#gm-flow-min', (el, v) => { el.value = String(v); el.dispatchEvent(new Event('input', {bubbles: true})); }, m);

for (const [name, dev, lang, theme] of [['desktop', DESKTOP, 'en', 'light'], ['phone', PHONE, 'tr', 'dark'], ['phone', PHONE, 'en', 'light'], ['desktop', DESKTOP, 'tr', 'dark']]) {
  test.describe(`${name} ${lang} ${theme}`, () => {
    test.use(dev);
    test('the timeline reads the score at every minute', async ({page}) => {
      const problems = await prepare(page, {lang, theme});
      const g = await openGame(page);
      const n = g.periods.length, mins = PSTART(n + 1) / 600;
      expect(await page.$eval('#gm-flow-min', el => [+el.min, +el.max, +el.value])).toEqual([0, mins, mins]);
      expect((await board(page)).at(-1), 'the final shows until the reader moves').toBe(false);
      // every minute: the scoreboard and the tip hold the play-by-play's score at that moment
      for (let m = 0; m <= mins; m++) {
        await setMinute(page, m);
        const [h, a] = scoreAt(g.flow, m * 600), [ba, bh, on] = await board(page);
        expect([ba, bh, on], `minute ${m}`).toEqual([a, h, true]);
        expect(await page.textContent('#gm-flow .fl-tip')).toContain(`${g.away} ${a} – ${h} ${g.home}`);
      }
      // each period's last minute is the score by period's running total; the last one is the final
      let h = 0, a = 0;
      for (const [i, [qh, qa]] of g.periods.entries()) {
        h += qh; a += qa;
        await setMinute(page, PSTART(i + 2) / 600);
        expect((await board(page)).slice(0, 2), `end of period ${i + 1}`).toEqual([a, h]);
      }
      expect([a, h]).toEqual([g.as, g.hs]);
      // the step buttons go a minute at a time and stop at the ends
      await setMinute(page, 1);
      await page.click('.fl-steps [data-go="-1"]');
      await page.click('.fl-steps [data-go="-1"]');
      expect(await page.$eval('#gm-flow-min', el => +el.value)).toBe(0);
      expect((await board(page)).slice(0, 2)).toEqual([0, 0]);
      for (let i = 0; i < 3; i++) await page.click('.fl-steps [data-go="1"]');
      expect(await page.$eval('#gm-flow-min', el => +el.value)).toBe(3);
      expect((await board(page)).slice(0, 2)).toEqual(scoreAt(g.flow, 1800).reverse());
      // the handle's centre is on the chart's cursor
      const [thumb, cur] = await page.evaluate(() => {
        const sl = document.querySelector('#gm-flow-min').getBoundingClientRect(), c = document.querySelector('#gm-flow .fl-cur').getBoundingClientRect();
        const v = +document.querySelector('#gm-flow-min').value / +document.querySelector('#gm-flow-min').max;
        return [sl.left + 11 + v * (sl.width - 22), c.left + c.width / 2];
      });
      expect(Math.abs(thumb - cur), 'handle under the cursor').toBeLessThanOrEqual(2);
      // the keyboard moves the slider too
      await page.focus('#gm-flow-min');
      await page.keyboard.press('ArrowRight');
      expect(await page.$eval('#gm-flow-min', el => +el.value)).toBe(4);
      expect((await board(page)).slice(0, 2)).toEqual(scoreAt(g.flow, 2400).reverse());
      if (name === 'desktop') {
        // a hover on the chart reads a play; leaving it goes back to the slider's minute
        const r = await page.$eval('#gm-flow', el => { const b = el.getBoundingClientRect(); return [b.left, b.top, b.width, b.height]; });
        await page.mouse.move(r[0] + r[2] * 0.8, r[1] + r[3] / 2);
        await page.mouse.move(r[0] + r[2] * 0.8 + 3, r[1] + r[3] / 2);
        await page.mouse.move(r[0] + r[2] / 2, r[1] - 60);
        expect((await board(page)).slice(0, 2), 'back to minute 4').toEqual(scoreAt(g.flow, 2400).reverse());
      } else {
        await noSidewaysScroll(page, 'game page');
      }
      await setMinute(page, Math.round(mins * 0.4));
      await page.$eval('#gm-flow-sec', el => el.scrollIntoView({block: 'center'}));
      await page.screenshot({path: `test-results/timeline-${name}-${lang}-${theme}.png`});
      if (lang === 'tr') expect(await page.evaluate(() => [...MISSING]), 'Turkish strings missing from lang/tr.json').toEqual([]);
      expect(problems, 'the page reported errors').toEqual([]);
    });
  });
}

// overtime: a game that went to two extra periods has 58 minutes, the overtimes' minutes reading the overtimes' scores
test.describe('overtime', () => {
  test.use(DESKTOP);
  test('the timeline runs through every overtime', async ({page}) => {
    const problems = await prepare(page);
    const g = await openGame(page);
    const end = PSTART(5);
    const ot = {...g, periods: [...g.periods, [4, 4], [7, 2]], hs: g.hs + 11, as: g.as + 6,
      flow: [...g.flow, [end + 900, g.hs + 2, g.as], [end + 2400, g.hs + 4, g.as + 4], [end + 3000 + 1200, g.hs + 9, g.as + 4], [end + 6000, g.hs + 11, g.as + 6]]};
    await page.evaluate(x => drawFlow(x), ot);
    expect(await page.$eval('#gm-flow-min', el => +el.max)).toBe(58);
    const want = {48: [g.hs, g.as], 49: [g.hs, g.as], 50: [g.hs + 2, g.as], 53: [g.hs + 4, g.as + 4], 55: [g.hs + 9, g.as + 4], 58: [g.hs + 11, g.as + 6]};
    for (const [m, [h, a]] of Object.entries(want)) {
      await setMinute(page, +m);
      expect((await board(page)).slice(0, 2), `minute ${m}`).toEqual([a, h]);
    }
    expect(await page.textContent('#gm-flow .fl-tip small')).toMatch(/^OT2 · /);
    expect(problems, 'the page reported errors').toEqual([]);
  });
});
