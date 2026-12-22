// A toy block with a cap and a post, for picmatch_check.py --real
const height = 40;   // [10:0.5:90] height of the block
const width = 60;    // [30:0.5:90] across
return union(
  colorize("#bf331f", translate([-width / 2, -20, 0], cube([width, 40, height]))),
  colorize("#264dbf", translate([10, -8, height], cube([16, 16, 16]))),
  colorize("#e6cc33", translate([-25, -26, 0], cube([10, 8, 24]))),
);
