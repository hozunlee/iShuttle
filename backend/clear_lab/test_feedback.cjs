const fs = require("node:fs");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const path = require("node:path");
const context = {};
vm.runInNewContext(
  fs.readFileSync(path.join(__dirname, "static/reel.js"), "utf8"),
  context,
);
const { plainResult, plainContact, armText } = context;
const sample = require("./sample.json");
const s = sample.shots[sample.best];
assert.match(plainResult(s), /후방까지 잘/);
assert.match(plainContact(s), /확인하기 어려워요/);
assert.match(
  plainContact({ ...s, contact: "머리 뒤 · 밀림 추정" }),
  /뒤로 밀린/,
);
assert.doesNotMatch(plainResult({ ...s, kind: "전위 타구" }), /잘/);
const arm = armText({ angle: 159, lift: 1.03 });
assert.match(arm, /21°/);
assert.match(arm, /몸통 한 길이/);
assert.doesNotMatch(arm, /정상|밀렸|잘했/);
