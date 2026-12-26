---
inclusion: always
---

# Time and credit budget

The user pays for every step. Keep work proportional to the task.

## Don't get stuck
- If the same command, test, or fix fails 3 times, stop retrying. Write down what was tried and the exact error, then either try a different approach or ask the user.
- Don't spend more than about 10 minutes (or about 15 tool calls) on one sub-problem. When you hit that, report the blocker to the user instead of looping.
- Don't re-run the full test suite after every small edit. Run the targeted test, and run the full suite once at the end.
- Don't re-read files you have already read in this session unless they changed.

## Size effort to the task
- Simple tasks (a small fix, rename, one endpoint, a question): no sub-agents, no planning documents, minimal exploration. Read only the files involved.
- Use parallel sub-agents only for large tasks that split into independent parts, and use at most 2 unless the user asks for more. Each sub-agent re-reads the codebase, which multiplies cost.
- Explore narrowly: search for the specific symbols you need instead of dumping whole directories or schema files.
- Keep command output small (filter, use `Select-Object -First N`) so it doesn't flood the context.

## Large tasks
- Before starting a task likely to take more than about 20 minutes, give the user a short plan with the parts and ask whether to do all of it or start with one part.
- Deliver in working increments (one feature area at a time) so progress isn't lost if the run is stopped.
