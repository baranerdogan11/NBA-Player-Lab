// Where a page opens: a link to another page (a league map logo low on Home or Standings, a club, a player) opens it at
// the top; back returns to the page left, not to its top.
import {test, expect} from '@playwright/test';
import {PHONE, DESKTOP, prepare, settled} from './site.js';

const y = page => page.evaluate(() => Math.round(scrollY));
const on = (page, hash, probe) => page.waitForFunction(([h, p]) => location.hash === h && !document.querySelector('#wipe.on') && document.body.dataset.page === p, [hash, probe]);

for (const [name, size] of [['phone', PHONE], ['desktop', DESKTOP]]) {
  test.describe(name, () => {
    test.use(size);
    test('a map logo opens the club page at the top, and back returns to the map', async ({page}) => {
      const problems = await prepare(page);
      await page.goto('./?l#home');
      await settled(page);
      await page.waitForFunction(() => document.querySelectorAll('#hm-map .lm-d').length === 30);
      await page.locator('#hm-map .lm-d[data-team="BOS"]').scrollIntoViewIfNeeded();
      const low = await y(page);
      expect(low, 'the Home map sits below the first screen').toBeGreaterThan(300);
      await page.click('#hm-map .lm-d[data-team="BOS"]', {force: true});
      await on(page, '#team/BOS', 'team');
      expect(await y(page)).toBe(0);
      await page.goBack();
      await on(page, '#home', 'home');
      await page.waitForFunction(() => document.querySelectorAll('#hm-map .lm-d').length === 30);
      await expect.poll(() => y(page), {message: 'back keeps the place on Home'}).toBeGreaterThan(300);
      expect(problems, 'the page reported errors').toEqual([]);
    });

    test('the Standings map opens the club page at the top', async ({page}) => {
      const problems = await prepare(page);
      await page.goto('./?l#standings/ratings');
      await settled(page);
      await page.waitForFunction(() => document.querySelectorAll('#st-ratings tbody tr').length === 30);
      await page.click('#st-tabs a[href="#standings/map"]');
      await on(page, '#standings/map', 'standings');
      await page.waitForFunction(() => document.querySelectorAll('#st-map .lm-d').length === 30);
      await page.setViewportSize({width: size.viewport.width, height: 480});   // short enough that the map scrolls
      await page.evaluate(() => scrollTo(0, 200));
      expect(await y(page)).toBeGreaterThan(0);
      await page.click('#st-map .lm-d[data-team="SAC"]', {force: true});
      await on(page, '#team/SAC', 'team');
      expect(await y(page)).toBe(0);
      expect(problems, 'the page reported errors').toEqual([]);
    });
  });
}
