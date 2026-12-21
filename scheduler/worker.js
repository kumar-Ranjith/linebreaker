// Starts the data workflows on GitHub Actions on a fixed schedule.
//
// Each cron in wrangler.toml maps to one workflow. For the lines workflow the
// Worker can first ask The Odds API (a free call) whether any game tips soon,
// and skip the start when none does. That saves Actions minutes. Any doubt
// (no key, a failed call) means the workflow is started anyway.

export const STATS_CRON = "23 10 * * *";

// The workflow acts on games that tip within 90 minutes. The extra ten
// minutes cover the time a run takes to start.
export const DUE_WITHIN_MINUTES = 100;

/** Which workflow a cron starts, and with which inputs. */
export function planFor(cron) {
  if (cron === STATS_CRON) {
    return { workflow: "stats_pull.yml", inputs: {}, checkGames: false };
  }
  return { workflow: "odds_pull.yml", inputs: { mode: "near_tip" }, checkGames: true };
}

/** True if any event tips after `now` and within `minutes` of it. */
export function gameDueSoon(events, now, minutes = DUE_WITHIN_MINUTES) {
  const latest = now.getTime() + minutes * 60 * 1000;
  return events.some((event) => {
    const tip = Date.parse(event.commence_time);
    return !Number.isNaN(tip) && tip > now.getTime() && tip <= latest;
  });
}

/**
 * Should the lines workflow start now? True unless The Odds API clearly says
 * no game is close. Errors are reported by status only, so the key (which is
 * part of the URL) never reaches a log.
 */
export async function linesAreDue(env, now, fetchFn = fetch) {
  if (!env.ODDS_API_KEY) return true;
  try {
    const url =
      "https://api.the-odds-api.com/v4/sports/basketball_nba/events?apiKey=" +
      encodeURIComponent(env.ODDS_API_KEY);
    const response = await fetchFn(url);
    if (!response.ok) {
      console.log(`game check failed with HTTP ${response.status}; starting anyway`);
      return true;
    }
    return gameDueSoon(await response.json(), now);
  } catch {
    console.log("game check failed; starting anyway");
    return true;
  }
}

/** Ask GitHub to start one workflow. Throws if GitHub does not accept it. */
export async function dispatch(env, workflow, inputs, fetchFn = fetch) {
  const url = `https://api.github.com/repos/${env.GITHUB_REPO}/actions/workflows/${workflow}/dispatches`;
  const response = await fetchFn(url, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${env.GITHUB_TOKEN}`,
      Accept: "application/vnd.github+json",
      "X-GitHub-Api-Version": "2022-11-28",
      "User-Agent": "linebreaker-scheduler",
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ ref: env.GITHUB_REF || "main", inputs }),
  });
  if (response.status !== 204) {
    throw new Error(`GitHub refused to start ${workflow}: HTTP ${response.status}`);
  }
}

export async function run(cron, env, now, fetchFn = fetch) {
  const plan = planFor(cron);
  if (plan.checkGames && !(await linesAreDue(env, now, fetchFn))) {
    console.log("no game tips soon; nothing started");
    return "skipped";
  }
  await dispatch(env, plan.workflow, plan.inputs, fetchFn);
  console.log(`started ${plan.workflow}`);
  return "started";
}

export default {
  async scheduled(controller, env) {
    await run(controller.cron, env, new Date(controller.scheduledTime));
  },
};
