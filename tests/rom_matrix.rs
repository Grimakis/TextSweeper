use model100_core::{Dvi, Machine, MachineConfig, MatrixKey, RomImage, debug};
use std::{env, fs};
fn word(m: &Machine, a: u16) -> u16 {
    u16::from_le_bytes([m.peek_memory(a), m.peek_memory(a + 1)])
}

fn key(m: &mut Machine, c: u8, r: u8) {
    let k = MatrixKey::new(c, r).unwrap();
    m.set_key(k, true);
    m.run_cycles(130000);
    m.set_key(k, false);
    m.run_cycles(120000);
}

fn line(m: &mut Machine, s: &str) {
    let rows = [
        "zaqo19 ", "xswp20", "cde[3-", "vfr;4=", "bgt'5", "nhy,6", "mju.7", "lki/8",
    ];
    for ch in s.chars() {
        let (r, c) = rows
            .iter()
            .enumerate()
            .find_map(|(r, keys)| keys.find(ch).map(|c| (r, c)))
            .unwrap();
        key(m, c as u8, r as u8);
    }
    key(m, 6, 7);
    m.run_cycles(900000);
}

fn screen(m: &Machine, tandy200: bool) -> Vec<u8> {
    if let Some(d) = m.dvi() {
        return d.text();
    }
    let l = if tandy200 { 0xfa30 } else { 0xfe00 };
    (l..l + if tandy200 { 640 } else { 320 })
        .map(|i| m.peek_memory(i))
        .collect()
}

fn key_count(tandy200: bool) -> u16 {
    if tandy200 { 0xfd1e } else { 0xffaa }
}
// Stop at INKEY$ or a blocking INPUT, excluding INKEY$'s own call to
// the character reader. Interrupts can return here with a key still queued.
fn wait(m: &mut Machine, tandy200: bool) {
    let poll = if tandy200 { 0x5aa9 } else { 0x4bea };
    let input = if tandy200 { 0x12f7 } else { 0x12cb };
    let until = m.cycles() + 600_000_000;
    loop {
        m.step_instruction().unwrap();
        let pc = m.registers().pc;
        if m.peek_memory(key_count(tandy200)) == 0
            && (pc == poll || (pc == input && word(m, m.registers().sp) != poll + 11))
        {
            break;
        }
        if m.cycles() > until {
            panic!(
                "timeout at {pc:04x} {}",
                String::from_utf8_lossy(&screen(m, tandy200))
            )
        }
    }
}
// Walk BASIC array records from ARYTAB to STREND. S% is a one-dimensional
// integer array with eight header bytes followed by one byte per tile.
fn emit(m: &Machine, tandy200: bool, start: u16, cycles: u128) {
    let ptr = if tandy200 { 0xf667 } else { 0xfbb4 };
    let mut a = word(m, ptr);
    let end = word(m, ptr + 2);
    let mut board = vec![];
    while a < end {
        let next = a + 5 + word(m, a + 3);
        assert!(next <= end);
        if word(m, a) == 0x5302 && m.peek_memory(a + 2) == 0 {
            board = (a + 8..next).map(|p| m.peek_memory(p)).collect();
        }
        a = next;
    }
    print!(
        "{} {} {}",
        cycles,
        end - start,
        m.registers().sp.checked_sub(end).unwrap()
    );
    for bytes in [screen(m, tandy200), board] {
        print!(" ");
        for b in bytes {
            print!("{b:02x}");
        }
    }
    println!();
}

fn main() {
    let args: Vec<_> = env::args().collect();
    let tandy200 = args[1] == "200";
    let crt = args[2] != "0";
    let name = match args[1].as_str() {
        "100" => "TRS-80_Model_100",
        "102" => "TANDY_Model_102.us",
        "200" => "Tandy_200.us",
        _ => panic!("expected model 100, 102 or 200"),
    };
    let rom = RomImage::system(fs::read(format!("{}/{name}.orig.bin", args[3])).unwrap()).unwrap();
    let mut m = Machine::new(
        MachineConfig {
            ram_size: model100_core::RamSize::KiB32,
        },
        rom,
    );
    if crt {
        let read = |s| fs::read(format!("{}/{s}", args[4])).unwrap();
        let mut d = Dvi::new(read("m40.rom"), read("m17.rom")).unwrap();
        d.mount(0, Some(read("DVI.DAT"))).unwrap();
        m.set_dvi(Some(d));
        m.reset();
    }
    m.run_cycles(if crt { 40000000 } else { 5500000 });
    key(&mut m, 6, 7);
    m.run_cycles(2000000);
    if crt {
        line(&mut m, "screen 1");
        if args[2] == "80" {
            line(&mut m, "width 80");
        }
    }
    let mut data = fs::read(&args[5]).unwrap();
    // Rebase line links to TXTTAB, then initialize the file and variable pointers.
    let start = word(&m, if tandy200 { 0xef67 } else { 0xf67c });
    let links: Vec<_> = model100_core::basic_lines(&data)
        .unwrap()
        .iter()
        .map(|l| (l.offset, l.next_offset))
        .collect();
    for (a, b) in links {
        data[a..a + 2].copy_from_slice(&(start + b as u16).to_le_bytes());
    }
    let end = start + data.len() as u16;
    data.push(26);
    debug::load_ram(&mut m, start, &data).unwrap();
    let v = if tandy200 { 0xf661 } else { 0xfbae };
    for i in 0..5 {
        debug::load_ram(&mut m, v + 2 * i, &(end + u16::from(i > 0)).to_le_bytes()).unwrap();
    }

    let dims = if tandy200 { 0xef08 } else { 0xf63b };
    assert_eq!(
        m.peek_memory(dims),
        if crt {
            25
        } else if tandy200 {
            16
        } else {
            8
        }
    );
    assert_eq!(
        m.peek_memory(dims + 1),
        if args[2] == "80" { 80 } else { 40 }
    );
    line(&mut m, "run");
    wait(&mut m, tandy200);
    // Each input line is one timed batch. @ resets to the title, ! presses F8
    // and | types Enter. Other bytes go through the ROM keyboard queue.
    let title = m.clone();
    let count = key_count(tandy200);
    for line in std::io::stdin().lines() {
        let line = line.unwrap();
        if line.starts_with('@') {
            m = title.clone();
        }
        let mark = m.cycles();
        // MENU leaves BASIC, so the final confirmation has no next INKEY$.
        if let Some(answer) = line.strip_prefix('>') {
            assert!(matches!(answer, "y" | "n"));
            debug::load_ram(&mut m, count, &[1, answer.as_bytes()[0], 0]).unwrap();
            m.run_cycles(5_000_000);
            assert_eq!(m.peek_memory(dims + 1), 40);
            print!("{} 0 0 ", m.cycles() - mark);
            for b in screen(&m, tandy200) {
                print!("{b:02x}");
            }
            println!();
            continue;
        }
        for ch in line.trim_start_matches('@').bytes() {
            if ch == b'!' {
                key(&mut m, 7, 7);
                wait(&mut m, tandy200);
                continue;
            }
            let ch = if ch == b'|' { 13 } else { ch };
            debug::load_ram(&mut m, count, &[1, ch, 0]).unwrap();
            wait(&mut m, tandy200);
        }
        emit(&m, tandy200, start, m.cycles() - mark);
    }
}
