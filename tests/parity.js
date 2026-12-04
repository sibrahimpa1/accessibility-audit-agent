const { contrast } = require("../web/contrast.js");
const pairs = JSON.parse(process.argv[2]);
console.log(JSON.stringify(pairs.map(([a, b]) => Math.round(contrast(a, b) * 10000) / 10000)));
