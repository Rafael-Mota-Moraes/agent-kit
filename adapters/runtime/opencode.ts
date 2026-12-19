import type { Plugin } from "@opencode/plugin";
import { execFile } from "node:child_process";

const kit: Plugin.Plugin = {
  id: "agent-kit",
  setup: async (ctx) => {
    const stop = new AbortController();
    const contexts = new Map<string, string>();
    const replies = new Map<string, string[]>();
    async function hook(id: string, name: string, fields = {}) {
      const payload = JSON.stringify({
        session_id: id, cwd: ctx.location.directory, hook_event_name: name, ...fields
      });
      return new Promise<string>((resolve) => {
        const child = execFile(__KIT__, ["hook", "opencode"], { timeout: 4000 },
          (error, stdout) => {
            try { resolve(error ? "" : JSON.parse(stdout).context); }
            catch { resolve(""); }
          });
        child.stdin?.on("error", () => {});
        child.stdin?.end(payload);
      });
    }
    const prompt = await ctx.session.hook("prompt", async (ev) => {
      replies.delete(ev.sessionID);
      const result = await hook(ev.sessionID, "UserPromptSubmit", { prompt: ev.prompt.text });
      contexts.set(ev.sessionID, result);
    });
    const context = await ctx.session.hook("context", async (ev) => {
      const text = contexts.get(ev.sessionID) || await hook(ev.sessionID, "Context");
      if (text) ev.system.push({ type: "text", text });
    });
    const tool = await ctx.tool.hook("execute.after", async (ev) => {
      await hook(ev.sessionID, "PostToolUse", { tool_name: ev.tool });
    });
    const events = (async () => {
      for await (const ev of ctx.event.subscribe({ signal: stop.signal })) {
        if (ev.type === "session.text.ended") {
          const parts = replies.get(ev.data.sessionID) || [];
          parts.push(ev.data.text);
          replies.set(ev.data.sessionID, parts);
        } else if (ev.type === "session.execution.succeeded" ||
                   ev.type === "session.execution.interrupted" ||
                   ev.type === "session.execution.failed") {
          const id = ev.data.sessionID;
          await hook(id, "Stop", { last_assistant_message: replies.get(id)?.join("\n") });
          replies.delete(id);
          contexts.delete(id);
        } else if (ev.type === "session.deleted") {
          await hook(ev.data.sessionID, "SessionEnd");
          contexts.delete(ev.data.sessionID);
          replies.delete(ev.data.sessionID);
        }
      }
    })().catch(() => {});
    return async () => {
      stop.abort();
      await events;
      for (const registration of [prompt, context, tool]) await registration.dispose();
    };
  }
};
export default kit;
