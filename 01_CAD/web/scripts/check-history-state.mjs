import assert from "node:assert/strict";
import { ownState, mergeOwn } from "../src/lib/history-state.ts";

assert.deepEqual(ownState(null), {});
assert.deepEqual(ownState("x"), {});
assert.deepEqual(ownState({ detail: "search", chat: true, __NA: true, __PRIVATE_NEXTJS_INTERNALS_TREE: {} }), { detail: "search", chat: true });  // Next의 키는 옮기지 않는다
assert.deepEqual(ownState({ detail: 3, chat: "yes" }), {});                                    // 타입이 다른 값은 버린다
assert.deepEqual(mergeOwn({ detail: "search", __NA: true }, { chat: true }), { detail: "search", chat: true });
assert.deepEqual(mergeOwn({ detail: "search", chat: true }, { chat: undefined }), { detail: "search" });
assert.deepEqual(mergeOwn({ detail: "dash" }, { detail: undefined }), {});
console.log("history-state: ok");
