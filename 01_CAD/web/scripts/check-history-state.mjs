import assert from "node:assert/strict";
import { ownState, mergeOwn, pushOwn, replaceOwn } from "../src/lib/history-state.ts";

assert.deepEqual(ownState(null), {});
assert.deepEqual(ownState("x"), {});
assert.deepEqual(ownState({ detail: "search", chat: true, __NA: true, __PRIVATE_NEXTJS_INTERNALS_TREE: {} }), { detail: "search", chat: true });  // Next의 키는 옮기지 않는다
assert.deepEqual(ownState({ detail: 3, chat: "yes" }), {});                                    // 타입이 다른 값은 버린다
assert.deepEqual(mergeOwn({ detail: "search", __NA: true }, { chat: true }), { detail: "search", chat: true });
assert.deepEqual(mergeOwn({ detail: "search", chat: true }, { chat: undefined }), { detail: "search" });
assert.deepEqual(mergeOwn({ detail: "dash" }, { detail: undefined }), {});

// pushOwn/replaceOwn는 Next의 키를 그대로 옮겨 쓴다(Next가 replaceState를 덧씌우기 전에 불려도 키가 떨어지지 않게)
globalThis.window = { dispatchEvent() {} };
globalThis.Event = globalThis.Event ?? class {};
globalThis.history = {
  state: null,
  pushState(s) { this.state = s; },
  replaceState(s) { this.state = s; },
};
const NEXT = { __NA: true, __PRIVATE_NEXTJS_INTERNALS_TREE: "t" };
history.state = { ...NEXT, detail: "search", chat: true };
replaceOwn({ chat: undefined });
assert.deepEqual(history.state, { ...NEXT, detail: "search" });
assert.equal("chat" in history.state, false);
pushOwn({ chat: true });
assert.deepEqual(history.state, { ...NEXT, detail: "search", chat: true });
history.state = null;
pushOwn({ detail: "dash" });
assert.deepEqual(history.state, { detail: "dash" });
console.log("history-state: ok");
