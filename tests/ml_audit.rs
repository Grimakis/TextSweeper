// Instruction-level checks for the minified alpha.1 array layout.
// No injected code or changes to guest RAM.
use super::{Machine, word};
use model100_core::Step;
use std::sync::atomic::{AtomicUsize, Ordering::Relaxed};

static COUNTS: [AtomicUsize; 6] = [const { AtomicUsize::new(0) }; 6];
pub fn report() {
    for (name, count) in [
        "bounds",
        "relocate",
        "decode",
        "placement/loss",
        "reveal",
        "row",
    ]
    .iter()
    .zip(&COUNTS)
    {
        eprintln!("{name} stores: {}", count.load(Relaxed));
    }
}

pub fn step(m: &mut Machine) {
    let r = m.registers();
    let step = m.step_instruction().unwrap();
    if r.pc < 0x8000 {
        return;
    }
    let Step::Executed { opcode } = step else {
        return;
    };
    let ptr = if m.peek_memory(1) == 171 {
        0xf667
    } else {
        0xfbb4
    };
    if ptr == 0xf667 && r.pc < 0xa000 {
        return;
    }
    // Exclude ROM extensions (DVI driver) and system hooks above STREND.
    if r.pc >= word(m, ptr + 2) {
        return;
    }
    let hl = u16::from_be_bytes([r.h, r.l]);
    let addr = match opcode {
        0x02 => u16::from_be_bytes([r.b, r.c]),
        0x12 => u16::from_be_bytes([r.d, r.e]),
        0x34..=0x36 | 0x70..=0x75 | 0x77 => hl,
        0xc5 | 0xd5 | 0xe5 | 0xf5 | 0xcd | 0xe3 => {
            let p = if opcode == 0xe3 { r.sp } else { r.sp - 2 };
            assert!(
                p >= word(m, ptr + 2) && p < ptr,
                "invalid stack store {p:04x}"
            );
            return;
        }
        // Only the non-writing opcodes used by the shipped routines.
        0
        | 1
        | 3..=0x0f
        | 0x11
        | 0x13..=0x1f
        | 0x21
        | 0x23..=0x27
        | 0x29
        | 0x2b..=0x2f
        | 0x33
        | 0x37
        | 0x39
        | 0x3b..=0x6f
        | 0x78..=0xbf
        | 0xc0..=0xc3
        | 0xc6
        | 0xc8..=0xca
        | 0xce
        | 0xd1
        | 0xd2
        | 0xd6
        | 0xda
        | 0xde
        | 0xe1
        | 0xe6
        | 0xeb
        | 0xee
        | 0xf1
        | 0xf6
        | 0xfa
        | 0xfe => return,
        _ => panic!("unexpected opcode {opcode:02x} at {:04x}", r.pc),
    };
    let mut a = word(m, ptr);
    let end = word(m, ptr + 2);
    let mut arrays = [(0u16, 0u16); 256];
    while a < end {
        let next = a + 5 + word(m, a + 3);
        assert!(next >= a + 8 && next <= end);
        arrays[m.peek_memory(a + 1) as usize] = (a + 8, next);
        a = next;
    }
    let (c, _) = arrays[67];
    let (e, ee) = arrays[69];
    let (f, fe) = arrays[70];
    let (s, se) = arrays[83];
    let (w, we) = arrays[87];
    let code = fe.saturating_sub(386);
    let pc = r.pc;
    let board = (s..se).contains(&addr);
    let within = |lo, hi| (lo..hi).contains(&addr);
    let (index, ok) = match pc {
        p if (c + 6..c + 44).contains(&p) => (0, within(c + 2, c + 6)),
        p if (c + 44..c + 78).contains(&p) => {
            // Only branch operands explicitly listed by the relocation table.
            let valid = [(e + 12, 243, ee), (code, 349, fe), (w + 4, 51, we)]
                .into_iter()
                .any(|(base, len, end)| {
                    if end == 0 || !within(base, base + len) {
                        return false;
                    }
                    (base + len..end - 1).step_by(2).any(|t| {
                        let offset = m.peek_memory(t) as u16;
                        offset > 0 && within(base + offset, base + offset + 2)
                    })
                });
            (1, valid)
        }
        p if (c + 78..c + 122).contains(&p) => (
            2,
            within(c + 6, c + 78) || within(e + 12, ee) || within(code, fe) || within(w + 4, we),
        ),
        p if (e + 12..e + 255).contains(&p) => {
            (3, board || within(e + 2, e + 4) || within(e + 6, e + 8))
        }
        p if (code..code + 349).contains(&p) => {
            (4, board || within(f, f + 8) || within(f + 16, code))
        }
        p if (w + 4..w + 55).contains(&p) => {
            let mut v = word(m, ptr - 2);
            while v < word(m, ptr) && word(m, v) != 0x4403 {
                v += 3 + m.peek_memory(v) as u16;
            }
            assert!(v < word(m, ptr));
            assert_eq!(m.peek_memory(v + 3), 32);
            let buf = word(m, v + 4);
            assert!(buf >= end);
            (5, within(buf, buf + 32))
        }
        _ => panic!("store outside ML routines at {pc:04x} to {addr:04x}"),
    };
    assert!(
        ok,
        "ML routine {index} at {pc:04x} wrote {addr:04x} outside allowed range"
    );
    COUNTS[index].fetch_add(1, Relaxed);
}
