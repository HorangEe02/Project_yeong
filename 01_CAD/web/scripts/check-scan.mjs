import assert from "node:assert/strict";
import { hasCameraApi, isClockwiseConvex, isPhotoFile, moveCorner, photoHint, photoName, toImagePoint } from "../src/lib/scan.ts";

assert.equal(photoName(new Date(2026, 11, 8, 21, 30, 45)), "photo-20261208-213045.jpg");
assert.match(photoName(new Date(2026, 0, 2, 3, 4, 5)), /^photo-\d{8}-\d{6}\.jpg$/);   // "photo-"로 시작해야 서버가 접두사를 다시 붙이지 않는다
assert.ok(isPhotoFile("A.JPG") && isPhotoFile("a.jpeg") && isPhotoFile("도면 1.png"));
assert.ok(!isPhotoFile("a.dxf") && !isPhotoFile("jpg") && !isPhotoFile("a.png.dxf"));
assert.equal(hasCameraApi({}), false);                                    // http://PC주소:3000 으로 들어온 폰
assert.equal(hasCameraApi({ mediaDevices: {} }), false);
assert.equal(hasCameraApi({ mediaDevices: { getUserMedia() {} } }), true);

const q = [[0, 0], [100, 0], [100, 50], [0, 50]];
assert.deepEqual(moveCorner(q, 0, -5, 10, 100, 50), [[0, 10], [100, 0], [100, 50], [0, 50]]);   // 그림 안으로 당긴다
assert.deepEqual(moveCorner(q, 2, 140, 70, 100, 50)[2], [100, 50]);
assert.deepEqual(q[0], [0, 0]);                                                                 // 원래 배열은 그대로
assert.equal(isClockwiseConvex(q), true);
assert.equal(isClockwiseConvex([...q].reverse()), false);
assert.equal(isClockwiseConvex([[0, 0], [100, 50], [100, 0], [0, 50]]), false);
assert.deepEqual(toImagePoint(150, 120, { left: 100, top: 100, width: 200, height: 100 }, 4000, 2000), [1000, 400]);
assert.deepEqual(toImagePoint(0, 0, { left: 100, top: 100, width: 200, height: 100 }, 4000, 2000), [0, 0]);
assert.deepEqual(toImagePoint(999, 999, { left: 100, top: 100, width: 200, height: 100 }, 4000, 2000), [4000, 2000]);
assert.match(photoHint(true), /SVG 복원본/);                              // 복원 도구가 있는 서버만 복원본을 말한다
assert.ok(!photoHint(false).includes("복원본") && !photoHint(undefined).includes("복원본"));   // 옛 서버(값 없음)도 거짓과 같다
assert.equal(photoHint(false), "종이 도면은 사진으로 올리면 펴서 정리해 등록할 수 있습니다.");
console.log("scan.ts 점검 통과");
