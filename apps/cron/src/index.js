// One POST per Cron Trigger. All scheduling logic lives in the API.
const JOBS = {
  "*/5 * * * *": "frequent",
  "0 * * * *": "hourly",
  "0 3 * * *": "daily",
};

export default {
  async scheduled(controller, env) {
    const job = JOBS[controller.cron];
    if (!job) return;
    await fetch(`${env.API_URL}/internal/jobs/${job}`, {
      method: "POST",
      headers: { "X-Cron-Secret": env.CRON_SECRET },
    });
  },
};
