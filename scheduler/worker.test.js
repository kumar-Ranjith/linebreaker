import assert from "node:assert/strict";
import { test } from "node:test";

import { STATS_CRON, dispatch, gameDueSoon, linesAreDue, planFor, run } from "./worker.js";

const NOW = new Date("2026-12-21T23:37:00Z");
const ENV = { GITHUB_REPO: "owner/repo", GITHUB_REF: "main", GITHUB_TOKEN: "gh-secret" };
const event = (time) => ({ commence_time: time });

/** A fake fetch that records calls and answers by host. */
function fakeFetch({ events = [], eventsStatus = 200, githubStatus = 204, throwOnEvents = false } = {}) {
  const calls = [];
  const fn = async (url, options) => {
    calls.push({ url, options });
    if (url.includes("the-odds-api.com")) {
      if (throwOnEvents) throw new Error("network down " + url);
      return { ok: eventsStatus === 200, status: eventsStatus, json: async () => events };
    }
    return { status: githubStatus };
  };
  fn.calls = calls;
  fn.github = () => calls.filter((call) => call.url.includes("api.github.com"));
  return fn;
}

test("the stats cron starts the stats workflow without a game check", () => {
  assert.deepEqual(planFor(STATS_CRON), { workflow: "stats_pull.yml", inputs: {}, checkGames: false });
});

test("any other cron starts the lines workflow in near-tip mode", () => {
  const plan = planFor("7,37 0-4,15-23 * * *");
  assert.equal(plan.workflow, "odds_pull.yml");
  assert.deepEqual(plan.inputs, { mode: "near_tip" });
  assert.equal(plan.checkGames, true);
});

test("a game inside the window is due", () => {
  assert.equal(gameDueSoon([event("2026-12-22T00:10:00Z")], NOW), true);
});

test("a game exactly at the edge of the window is due", () => {
  assert.equal(gameDueSoon([event("2026-12-22T01:17:00Z")], NOW), true);
});

test("a game just past the window is not due", () => {
  assert.equal(gameDueSoon([event("2026-12-22T01:18:00Z")], NOW), false);
});

test("a game that has already tipped is not due", () => {
  assert.equal(gameDueSoon([event("2026-12-21T23:30:00Z"), event("2026-12-21T23:37:00Z")], NOW), false);
});

test("no events, or an unreadable time, is not due", () => {
  assert.equal(gameDueSoon([], NOW), false);
  assert.equal(gameDueSoon([event("soon"), {}], NOW), false);
});

test("without an Odds API key the lines workflow always starts", async () => {
  const fetchFn = fakeFetch();
  assert.equal(await linesAreDue(ENV, NOW, fetchFn), true);
  assert.equal(fetchFn.calls.length, 0);
});

test("a failed game check starts the workflow anyway", async () => {
  const env = { ...ENV, ODDS_API_KEY: "odds-secret" };
  assert.equal(await linesAreDue(env, NOW, fakeFetch({ eventsStatus: 500 })), true);
  assert.equal(await linesAreDue(env, NOW, fakeFetch({ throwOnEvents: true })), true);
});

test("a failed game check never logs the key", async () => {
  const env = { ...ENV, ODDS_API_KEY: "odds-secret" };
  const logged = [];
  const original = console.log;
  console.log = (...parts) => logged.push(parts.join(" "));
  try {
    await linesAreDue(env, NOW, fakeFetch({ eventsStatus: 401 }));
    await linesAreDue(env, NOW, fakeFetch({ throwOnEvents: true }));
  } finally {
    console.log = original;
  }
  assert.equal(logged.length, 2);
  assert.ok(logged.every((line) => !line.includes("odds-secret")));
});

test("with a key and no game soon, nothing is started", async () => {
  const env = { ...ENV, ODDS_API_KEY: "odds-secret" };
  const fetchFn = fakeFetch({ events: [event("2026-12-22T03:10:00Z")] });
  assert.equal(await run("7,37 0-4,15-23 * * *", env, NOW, fetchFn), "skipped");
  assert.equal(fetchFn.github().length, 0);
});

test("with a key and a game soon, the lines workflow is started", async () => {
  const env = { ...ENV, ODDS_API_KEY: "odds-secret" };
  const fetchFn = fakeFetch({ events: [event("2026-12-22T00:10:00Z")] });
  assert.equal(await run("7,37 0-4,15-23 * * *", env, NOW, fetchFn), "started");
  const [call] = fetchFn.github();
  assert.equal(call.url, "https://api.github.com/repos/owner/repo/actions/workflows/odds_pull.yml/dispatches");
  assert.equal(call.options.method, "POST");
  assert.equal(call.options.headers.Authorization, "Bearer gh-secret");
  assert.deepEqual(JSON.parse(call.options.body), { ref: "main", inputs: { mode: "near_tip" } });
});

test("the stats cron starts the stats workflow and makes no game check", async () => {
  const env = { ...ENV, ODDS_API_KEY: "odds-secret" };
  const fetchFn = fakeFetch();
  assert.equal(await run(STATS_CRON, env, NOW, fetchFn), "started");
  assert.equal(fetchFn.calls.length, 1);
  assert.ok(fetchFn.calls[0].url.endsWith("/stats_pull.yml/dispatches"));
});

test("a refusal from GitHub is an error that names the status, not the token", async () => {
  await assert.rejects(
    dispatch(ENV, "odds_pull.yml", {}, fakeFetch({ githubStatus: 401 })),
    (error) => error.message.includes("HTTP 401") && !error.message.includes("gh-secret"),
  );
});
