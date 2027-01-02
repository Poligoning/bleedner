A small one: scripts work more often on the first try, for AI agents and for you.

### New

- **Words that AI agents try first now work:** `cube([2,1,0.5], center=true)`, `cylinder(r1=, r2=, h=)`, `bevel(0.05)`, `mirror(x, keep=false)`, `shell(0.1, open_bottom=true)`, `color("#ff3344")`, `prism(6, r, h)`,
  `rot(..., origin="center")`, `fog(density=)`, `metalness=`, and the metals iron, silver, bronze and titanium. Where a word is missing, like `capsule`, the error says what to write.

### Mended

- Colours like `(220,40,40)` gave a white picture. Now the error tells you the right numbers.
- `bleedner motion` still finds the weapon when another part of the script has an error.

### Good to know

- Old scripts give the same files as in 1.4.0, unless they said `mat("iron")`, silver, bronze or titanium: those were plain and are real metals now.
- `bleedner-gpu.kernels` is the same as in 1.4.0, so you can keep the one you have.

### Downloads

| System | File |
|---|---|
| Linux (64-bit PC) | `bleedner-VERSION-linux-x86_64.tar.gz` |
| Mac (Apple chip, macOS 15 or later) | `bleedner-VERSION-macos-arm64.tar.gz` |
| Windows 10 and 11 | `bleedner-VERSION-windows-x86_64.zip` |

Unpack it and open `START.txt`, it has the first commands. The programs aren't signed, so your Mac or Windows may complain the first time; `START.txt`
says what to do. The live preview needs SDL 3.
