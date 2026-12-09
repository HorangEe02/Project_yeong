import assert from "node:assert/strict";
import { needsPhotoName, uniquePhotoName } from "../src/lib/photo-name.ts";

for (const n of ["image.jpg", "IMAGE.JPG", "image.jpeg", "image.png"]) assert.equal(needsPhotoName(n), true, n);
for (const n of ["IMG_0001.jpg", "image.tiff", "image (1).jpg", "bracket.png", "image.jpg.png"]) assert.equal(needsPhotoName(n), false, n);

const at = new Date(2026, 11, 9, 15, 30, 12);
const jpg = { name: "image.jpg", type: "image/jpeg" };
const png = { name: "image.png", type: "image/png" };
assert.equal(uniquePhotoName(at, jpg, new Set()), "photo-20261209-153012.jpg");
assert.equal(uniquePhotoName(at, png, new Set()), "photo-20261209-153012.png");
assert.equal(uniquePhotoName(new Date(2026, 0, 5, 9, 3, 7), jpg, new Set()), "photo-20260105-090307.jpg");
assert.equal(uniquePhotoName(at, jpg, new Set(["photo-20261209-153012.jpg"])), "photo-20261209-153012-2.jpg");   // 같은 초에 두 장
assert.equal(uniquePhotoName(at, jpg, new Set(["photo-20261209-153012.jpg", "photo-20261209-153012-2.jpg"])), "photo-20261209-153012-3.jpg");
assert.equal(uniquePhotoName(at, png, new Set(["PHOTO-20261209-153012.JPG"])), "photo-20261209-153012-2.png");    // 확장자가 달라도 부품 번호는 겹친다
assert.equal(uniquePhotoName(at, { name: "IMG.JPEG", type: "" }, new Set()), "photo-20261209-153012.jpg");        // type이 비면 이름으로
assert.equal(uniquePhotoName(at, { name: "image.PNG", type: "" }, new Set()), "photo-20261209-153012.png");
console.log("photo-name: ok");
