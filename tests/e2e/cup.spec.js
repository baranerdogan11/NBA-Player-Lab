// The NBA Cup final (games.json "cup", games/<gid>.json with "cup": true): a card on Games, its game page and a row in
// both clubs' Results, each labelled as the Cup final, and counted in no record. The fixture has no Cup final, so these
// tests serve one: the fixture's last final again, as game 0062600001 the day after it (or, before it is played, as a
// game to come).
import {test, expect} from '@playwright/test';
/* global get */
import {DESKTOP, PHONE, prepare, settled} from './site.js';

test.use(DESKTOP);

const GID = '0062600001';
const DAY = 864e5;

// serves games.json with a "cup" list and the Cup final's game file; played false makes it a game to come
async function serveCup(page, played = true) {
  let cup = null;
  await page.route(/\/games\.json(\?|$)/, async r => {
    const d = await (await r.fetch()).json();
    const src = d.games.filter(g => g.hs != null).pop(), t = new Date(Date.parse(src.time) + DAY).toISOString().replace('.000', '');
    cup = {...src, gid: GID, time: t, date: new Date(Date.parse(src.date) + DAY).toISOString().slice(0, 10), src: src.gid};
    const listed = {...cup};
    delete listed.src;
    if (!played) Object.assign(listed, {hs: null, as: null}), delete listed.periods;
    await r.fulfill({json: {...d, cup: [listed]}});
  });
  await page.route(new RegExp(`/games/${GID}\\.json(\\?|$)`), async r => {
    const g = await (await page.request.get(r.request().url().replace(GID, cup.src))).json();
    await r.fulfill({json: {...g, gid: GID, date: cup.date, cup: true}});
  });
  return () => cup;
}

test('the Cup final is the latest day on Games, its card labelled, and it opens its game page', async ({page}) => {
  const problems = await prepare(page);
  const cup = await serveCup(page);
  await page.goto('./?l#games');
  await settled(page);
  const card = page.locator(`#gm-list a.card[data-gid="${GID}"]`);
  await expect(card.locator('.cup')).toHaveText('NBA Cup final');
  await expect(card.locator('.ft')).toHaveText('Final');
  expect(await page.locator('#gm-dates [aria-current="true"]').getAttribute('href')).toBe(`#games/${cup().date}`);
  await card.click();
  await page.waitForFunction(() => document.body.dataset.page === 'game' && !document.querySelector('#gm-final').hidden && document.querySelectorAll('#gm-box table').length === 2);
  await expect(page.locator('#gm-board .mid small')).toContainText('Final · NBA Cup final · ');
  await expect(page.locator('#gm-board .score')).toHaveText(`${cup().as}${cup().hs}`);
  await page.screenshot({path: 'test-results/cup-game-desktop-en.png'});
  await page.goto('./?l#games');
  await settled(page);
  await page.waitForTimeout(600);
  await page.screenshot({path: 'test-results/cup-games-desktop-en.png'});
  expect(problems).toEqual([]);
});

test('both clubs list the Cup final in Results, labelled, outside the record Standings counts', async ({page}) => {
  const problems = await prepare(page);
  const cup = await serveCup(page);
  await page.goto('./?l#standings/league');
  await settled(page);
  const g = await page.evaluate(() => get('games.json').then(d => d.cup[0]));
  const st = await page.evaluate(() => Object.fromEntries([...document.querySelectorAll('#st-body tr[data-team]')].map(tr => [tr.dataset.team, `${tr.children[2].textContent}-${tr.children[3].textContent}`])));
  for (const code of [g.home, g.away]) {
    await page.evaluate(c => { location.hash = `team/${c}`; }, code);
    await page.waitForFunction(c => document.body.dataset.page === 'team' && document.querySelector('#tm-past tbody tr[data-gid]') && location.hash === `#team/${c}`, code);
    await page.evaluate(() => { document.querySelector('#tm-past').closest('details').open = true; });
    const row = page.locator(`#tm-past tr[data-gid="${GID}"]`);
    await expect(row.locator('small.cup')).toHaveText('NBA Cup final');
    expect(await row.locator('td[data-rec]').count()).toBe(0);
    const recs = await page.$$eval('#tm-past td[data-rec]', tds => tds.map(td => td.textContent));
    expect(recs[0], `${code}'s record after its last game`).toBe(st[code]);
    const tiles = await page.$$eval('#tm-tiles .tile b', bs => bs.slice(0, 2).map(b => b.textContent).join('-'));
    expect(tiles).toBe(st[code]);
    await row.scrollIntoViewIfNeeded();
    await page.screenshot({path: `test-results/cup-results-${code}-desktop-en.png`});
  }
  expect(cup().gid).toBe(GID);
  expect(problems).toEqual([]);
});

test('before it is played, the Cup final opens a preview labelled as the Cup final', async ({page}) => {
  const problems = await prepare(page);
  await serveCup(page, false);
  await page.goto(`./?l#game/${GID}`);
  await settled(page);
  await page.waitForFunction(() => document.body.dataset.page === 'game' && !document.querySelector('#gm-pre').hidden);
  await expect(page.locator('#gm-board .mid small')).toContainText('Tip-off · NBA Cup final · ');
  expect(problems).toEqual([]);
});

test.describe('phone, Turkish', () => {
  test.use(PHONE);
  test('the Cup final card and game page read NBA Kupası finali', async ({page}) => {
    const problems = await prepare(page, {lang: 'tr', theme: 'dark'});
    await serveCup(page);
    await page.goto('./?l#games');
    await settled(page);
    await expect(page.locator(`#gm-list a.card[data-gid="${GID}"] .cup`)).toHaveText('NBA Kupası finali');
    await page.locator(`#gm-list a.card[data-gid="${GID}"]`).scrollIntoViewIfNeeded();
    await page.screenshot({path: 'test-results/cup-games-phone-tr.png'});
    await page.goto(`./?l#game/${GID}`);
    await settled(page);
    await expect(page.locator('#gm-board .mid small')).toContainText('NBA Kupası finali');
    await page.screenshot({path: 'test-results/cup-game-phone-tr.png'});
    expect(problems).toEqual([]);
  });
});
