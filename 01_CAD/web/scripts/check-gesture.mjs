import assert from "node:assert/strict";
import { createGesture } from "../src/lib/gesture.ts";

let g = createGesture();
g.down({ id: 1, x: 10, y: 10 });
assert.deepEqual(g.move({ id: 1, x: 15, y: 12 }), { pan: { dx: 5, dy: 2 } });
assert.deepEqual(g.move({ id: 1, x: 15, y: 20 }), { pan: { dx: 0, dy: 8 } });
assert.deepEqual(g.move({ id: 9, x: 0, y: 0 }), {});                  // 누르지 않은 포인터

g = createGesture();
g.down({ id: 1, x: 0, y: 0 });
g.down({ id: 2, x: 100, y: 0 });
assert.deepEqual(g.move({ id: 2, x: 200, y: 0 }), { zoom: 2 });        // 둘이면 배율만 낸다
assert.deepEqual(g.move({ id: 1, x: 100, y: 0 }), { zoom: 0.5 });
g.down({ id: 3, x: 50, y: 50 });                                       // 셋째 손가락
assert.equal(g.count(), 2);
assert.deepEqual(g.move({ id: 3, x: 60, y: 60 }), {});
g.up(2);                                                               // 하나를 떼도 도면이 튀지 않는다
assert.deepEqual(g.move({ id: 1, x: 103, y: 0 }), { pan: { dx: 3, dy: 0 } });
g.up(1);
g.up(1);                                                               // 취소가 겹쳐 와도 된다
assert.equal(g.count(), 0);

g = createGesture();
g.down({ id: 1, x: 5, y: 5 });
g.down({ id: 2, x: 5, y: 5 });
assert.deepEqual(g.move({ id: 2, x: 15, y: 5 }), {});                  // 앞 거리가 0이면 배율을 내지 않는다
assert.deepEqual(g.move({ id: 2, x: 25, y: 5 }), { zoom: 2 });
console.log("gesture: ok");
