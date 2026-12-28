const { test } = require("node:test");
const assert = require("node:assert/strict");
const P = require("../project.js");
const fixture = require("../examples/eight-bar-artist-test.json");

test("artist session round-trips and exports every note on its own track", () => {
  const project = P.migrate(JSON.parse(JSON.stringify(fixture)));
  assert.deepEqual(project, fixture);
  const bytes = Buffer.from(P.midi(project));
  assert.equal(bytes.readUInt16BE(10), 4);
  assert.equal(bytes.readUInt16BE(12), 480);
  let offset = 14;
  for (let track = 0; track < 4; track++) {
    assert.equal(bytes.toString("ascii", offset, offset + 4), "MTrk");
    const end = offset + 8 + bytes.readUInt32BE(offset + 4);
    offset += 8;
    let tick = 0;
    const ons = [], offs = [];
    const vlq = () => {
      let n = 0, b;
      do { b = bytes[offset++]; n = n * 128 + (b & 127); } while (b & 128);
      return n;
    };
    while (offset < end) {
      tick += vlq();
      const status = bytes[offset++];
      if (status === 255) {
        const type = bytes[offset++], length = vlq();
        if (type === 3) assert.equal(bytes.toString("utf8", offset, offset + length), project.tracks[track - 1].name);
        if (type === 81) assert.equal(bytes.readUIntBE(offset, length), 500000);
        if (type === 47) assert.equal(tick, 15360);
        offset += length;
      } else {
        const pitch = bytes[offset++], velocity = bytes[offset++];
        assert.equal(status & 15, track - 1);
        if ((status & 240) === 144) ons.push({ tick, pitch, velocity });
        if ((status & 240) === 128) offs.push({ tick, pitch });
      }
    }
    if (track) {
      const notes = project.clips[track - 1].notes;
      assert.deepEqual(ons, notes.map(n => ({ tick: n.startTick, pitch: n.pitch, velocity: n.velocity })));
      assert.deepEqual(offs, notes.map(n => ({ tick: n.startTick + n.durationTicks, pitch: n.pitch })));
    }
    assert.equal(offset, end);
  }
  assert.equal(offset, bytes.length);
});
