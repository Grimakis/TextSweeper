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

// The ROM may rebuild links on CLEAR. At each input boundary the complete
// relocated program, including the final zero link, must still match.
fn check_program(m: &Machine, start: u16, expected: &[u8]) {
    for (offset, &byte) in expected.iter().enumerate() {
        let address = start + offset as u16;
        assert_eq!(
            m.peek_memory(address),
            byte,
            "program changed at {address:04x}"
        );
    }
}

fn import_basic(m: &mut Machine, name: &str, bytes: &[u8]) {
    use model100_core::{RamFile, RamFileKind};
    let limit = m.cycles() + 80_000_000;
    while !m.at_ram_file_import_point() {
        m.step_instruction().unwrap();
        assert!(m.cycles() < limit, "no RAM menu import point");
    }
    m.import_ram_file(RamFile::new(name, RamFileKind::Basic, bytes).unwrap())
        .unwrap();
}

// Model 102, dev.11 opening. Exercise the keyboard matrix so F8 can interrupt
// the normal idle loop between polls, including while the cursor blinks.
fn post_reveal_f8(title: &Machine, start: u16, data: &[u8]) {
    use model100_core::RtcClock;
    let press = |m: &mut Machine, col, row| {
        key(m, col, row);
        wait(m, false);
        check_program(m, start, data);
    };
    let mut opened = title.clone();
    press(&mut opened, 6, 0); // Space
    press(&mut opened, 4, 2); // 3, 32x24
    let difficulty_poll = word(&opened, 0xf67a);
    press(&mut opened, 4, 3); // 4, Classic
    // Offset the emulated RTC to reproduce the photographed opening.
    opened.set_rtc_clock(RtcClock::External);
    // Match the same absolute RTC phase across loader speeds and warm resets.
    let target = 113_500_000u128;
    opened.advance_rtc_clock((target - opened.rtc_cycles()).try_into().unwrap());
    opened.set_rtc_clock(RtcClock::CpuCycles);
    press(&mut opened, 6, 0);
    let display = screen(&opened, false);
    assert_eq!(&display[205..208], b"625");
    let rows: [&[u8]; 7] = [
        b"212", b"1 1", b"11 1121", b"1     1", b"211   1", b"1 112", b"211",
    ];
    for (index, row) in rows.into_iter().enumerate() {
        let pos = (8 + index) * 40 + 8 + [12, 12, 11, 11, 11, 13, 13][index];
        assert_eq!(&display[pos..pos + row.len()], row);
    }
    let gameplay_poll = word(&opened, 0xf67a);
    for delay in [
        0, 120_000, 1_000_000, 3_000_000, 12_288_000, 24_576_000, 73_728_000,
    ] {
        let mut m = opened.clone();
        m.run_cycles(delay);
        assert_eq!(m.peek_memory(0xf95f), 1);
        check_program(&m, start, data);
        press(&mut m, 7, 7); // F8
        assert!(screen(&m, false).windows(7).any(|s| s == b"[T]itle"));
        press(&mut m, 2, 4); // T
        assert_eq!(screen(&m, false), screen(title, false));
        assert_eq!(m.registers().sp, title.registers().sp);
        for address in (0xf95f..0xf962).chain(0xfbae..0xfbb8) {
            assert_eq!(m.peek_memory(address), title.peek_memory(address));
        }
        press(&mut m, 6, 0);
        press(&mut m, 4, 5); // 6, 64x24
        assert_eq!(word(&m, 0xf67a), difficulty_poll); // Loader finished at difficulty poll
        press(&mut m, 4, 3);
        press(&mut m, 6, 0);
        assert_eq!(screen(&m, false).len(), 2000);
        assert_eq!(word(&m, 0xf67a), gameplay_poll); // Gameplay poll after second reveal
        println!("Passed after {delay} idle cycles");
    }
}

fn main() {
    let args: Vec<_> = env::args().collect();
    let diagnostic = args.get(6).is_some_and(|a| a == "--dev11-f8");
    let ram_size = if diagnostic {
        assert_eq!((&*args[1], &*args[2]), ("102", "40"));
        match args[7].as_str() {
            "24" => model100_core::RamSize::KiB24,
            "32" => model100_core::RamSize::KiB32,
            _ => panic!("expected 24 or 32 KiB"),
        }
    } else {
        model100_core::RamSize::KiB32
    };
    let tandy200 = args[1] == "200";
    let crt = args[2] != "0";
    let name = match args[1].as_str() {
        "100" => "TRS-80_Model_100",
        "102" => "TANDY_Model_102.us",
        "200" => "Tandy_200.us",
        _ => panic!("expected model 100, 102 or 200"),
    };
    let rom = RomImage::system(fs::read(format!("{}/{name}.orig.bin", args[3])).unwrap()).unwrap();
    let mut m = Machine::new(MachineConfig { ram_size }, rom);
    if crt {
        let read = |s| fs::read(format!("{}/{s}", args[4])).unwrap();
        let mut d = Dvi::new(read("m40.rom"), read("m17.rom")).unwrap();
        d.mount(0, Some(read("DVI.DAT"))).unwrap();
        m.set_dvi(Some(d));
        m.reset();
    }
    let mut data = fs::read(&args[5]).unwrap();
    let launch = if diagnostic {
        args.get(8).map(String::as_str).unwrap_or("direct")
    } else {
        "direct"
    };
    match launch {
        "direct" => {}
        "named" | "relocated" => {
            if launch == "relocated" {
                // A separate one-line BASIC program (1 END) before TSWEEP.
                import_basic(&mut m, "DEMO", &[7, 128, 1, 0, 0x80, 0, 0, 0]);
            }
            import_basic(&mut m, "TSWEEP", &data);
        }
        _ => panic!("expected direct, named or relocated"),
    };
    m.run_cycles(if crt { 40000000 } else { 5500000 });
    key(&mut m, 6, 7);
    m.run_cycles(2000000);
    if crt {
        line(&mut m, "screen 1");
        if args[2] == "80" {
            line(&mut m, "width 80");
        }
    }
    if launch != "direct" {
        for &ch in b"run\"tsweep\"\r" {
            debug::load_ram(&mut m, key_count(tandy200), &[1, ch, 0]).unwrap();
            wait(&mut m, tandy200);
        }
    }
    // Build the expected relocated image separately from the named RAM file.
    let start = word(&m, if tandy200 { 0xef67 } else { 0xf67c });
    let links: Vec<_> = model100_core::basic_lines(&data)
        .unwrap()
        .iter()
        .map(|l| (l.offset, l.next_offset))
        .collect();
    for (a, b) in links {
        if diagnostic {
            assert_eq!(
                u16::from_le_bytes([data[a], data[a + 1]]),
                0x8001 + b as u16,
                "invalid original line link at {a}"
            );
        }
        data[a..a + 2].copy_from_slice(&(start + b as u16).to_le_bytes());
    }
    let v = if tandy200 { 0xf661 } else { 0xfbae };
    if launch == "direct" {
        let end = start + data.len() as u16;
        data.push(26);
        debug::load_ram(&mut m, start, &data).unwrap();
        for i in 0..5 {
            debug::load_ram(&mut m, v + 2 * i, &(end + u16::from(i > 0)).to_le_bytes()).unwrap();
        }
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
    if launch == "direct" {
        line(&mut m, "run");
        wait(&mut m, tandy200);
    }
    // Each input line is one timed batch. @ resets to the title, ! presses F8
    // and | types Enter. Other bytes go through the ROM keyboard queue.
    let title = m.clone();
    let title_screen = screen(&m, tandy200);
    check_program(&m, start, &data);
    if diagnostic {
        return post_reveal_f8(&title, start, &data);
    }
    let count = key_count(tandy200);
    for line in std::io::stdin().lines() {
        let line = line.unwrap();
        if line.starts_with('@') {
            m = title.clone();
        }
        let mark = m.cycles();
        // MENU leaves BASIC, so the final confirmation has no next INKEY$.
        if let Some(answer) = line.strip_prefix('>') {
            assert!(matches!(answer, "m" | "n"));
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
            } else {
                let ch = if ch == b'|' { 13 } else { ch };
                debug::load_ram(&mut m, count, &[1, ch, 0]).unwrap();
                wait(&mut m, tandy200);
            }
            check_program(&m, start, &data);
        }
        if screen(&m, tandy200) == title_screen {
            assert_eq!(m.registers().sp, title.registers().sp, "title stack drift");
            for address in (v..v + 10).chain(if tandy200 { 0..0 } else { 0xf95f..0xf962 }) {
                assert_eq!(
                    m.peek_memory(address),
                    title.peek_memory(address),
                    "title file/array pointer or F8 trap changed at {address:04x}"
                );
            }
        }
        emit(&m, tandy200, start, m.cycles() - mark);
    }
}
