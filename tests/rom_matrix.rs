use model100_core::{Dvi, Machine, MachineConfig, MatrixKey, RomImage, debug};
use std::{env, fs};
fn word(m: &Machine, a: u16) -> u16 {
    u16::from_le_bytes([m.peek_memory(a), m.peek_memory(a + 1)])
}

#[cfg(ml_audit)]
mod ml_audit;
fn advance(m: &mut Machine, cycles: u64) {
    #[cfg(ml_audit)]
    {
        let until = m.cycles() + u128::from(cycles);
        while m.cycles() < until {
            ml_audit::step(m);
        }
    }
    #[cfg(not(ml_audit))]
    m.run_cycles(cycles);
}
fn key(m: &mut Machine, c: u8, r: u8) {
    let k = MatrixKey::new(c, r).unwrap();
    m.set_key(k, true);
    advance(m, 130000);
    m.set_key(k, false);
    advance(m, 120000);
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
    advance(m, 900000);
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
        #[cfg(ml_audit)]
        ml_audit::step(m);
        #[cfg(not(ml_audit))]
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
fn read_board(m: &Machine, tandy200: bool) -> Vec<u8> {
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
    board
}

fn emit(m: &Machine, tandy200: bool, start: u16, cycles: u128) {
    let board = read_board(m, tandy200);
    let end = word(m, if tandy200 { 0xf669 } else { 0xfbb6 });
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

// A two-byte gap before the empty BASIC slot. No edits to TSWEEP,
// ROM pointers, paste contents or game variables.
fn directory_gap(m: &mut Machine, start: u16, data: &[u8], old: bool) {
    assert_eq!(word(m, 0xfbae), 39237);
    assert_eq!(word(m, 0xfbb2), if old { 39236 } else { 39238 });
    let title = screen(m, false);
    let send = |m: &mut Machine, keys: &[u8]| {
        for &ch in keys {
            debug::load_ram(m, key_count(false), &[1, ch, 0]).unwrap();
            wait(m, false);
            check_program(m, start, data);
        }
    };
    // Custom 50 mines, open the centre, reveal tile 18, lose on tile 20.
    send(m, b" 550\r ddwww dd ");
    assert!(screen(m, false).windows(5).any(|s| s == b"LOSE!"));
    if old {
        assert_eq!(word(m, 0xf99a), 39233);
        assert_eq!(word(m, 0xf9a5), 39235);

        // Last safe screen position, mine index, board base and X mask.
        for (i, value) in [26, 20, 40416, 31].into_iter().enumerate() {
            assert_eq!(word(m, 39932 + 2 * i as u16), value);
        }
        debug::load_ram(m, key_count(false), &[1, b'y', 0]).unwrap();
        let limit = m.cycles() + 10_000_000;
        while m.registers().pc != 0x227a {
            m.step_instruction().unwrap();
            assert!(m.cycles() < limit);
        }
        let r = m.registers();
        assert_eq!(u16::from_be_bytes([r.h, r.l]), 39235);
        assert_eq!(u16::from_be_bytes([r.b, r.c]), 697);
        check_program(m, start, data);
        wait(m, false);
        assert!(
            screen(m, false)
                .windows(15)
                .any(|s| s == b"?UL Error in 78")
        );
        assert_eq!(word(m, 0xfba3), 37175);
        assert_eq!(word(m, 0xfbb0), 38539);
        assert_eq!(word(m, 0xfbb2), 38539);
        let bytes = |a: u16, n: u16| (a..a + n).map(|p| m.peek_memory(p)).collect::<Vec<_>>();
        assert_eq!(
            bytes(39231, 12),
            [0, 0, 0, 0, 75, 153, 20, 0, 224, 157, 31, 0]
        );
        assert_eq!(
            bytes(38539, 23),
            [
                3, 71, 0, 13, 11, 128, 2, 77, 0, 0, 0, 2, 80, 0, 0, 0, 2, 75, 0, 0, 0, 2, 66
            ]
        );
        println!("Reproduced alpha.1 UL in 78 from directory gap");
    } else {
        assert_eq!(word(m, 39934), 26);
        assert_eq!(word(m, 39936), 20);
        send(m, b"y");
        assert_eq!(screen(m, false), title);
        assert_eq!(word(m, 0xfbb2), 39238);
        send(m, b" 1 ");
        key(m, 7, 7);
        wait(m, false);
        send(m, b"t");
        assert_eq!(screen(m, false), title);
        assert_eq!(word(m, 0xfbb2), 39238);
        lcd_replay(m, start, data);
    }
}

// Follow the physical Model 102 LCD replay path without resetting the ROM.
fn lcd_replay(title: &Machine, start: u16, data: &[u8]) {
    let mut m = title.clone();
    let vartab = word(title, 0xfbb2);
    assert!(usize::from(vartab) >= usize::from(start) + data.len());
    let press = |m: &mut Machine, col, row| {
        key(m, col, row);
        wait(m, false);
        check_program(m, start, data);
        assert_eq!(word(m, 0xfbb2), vartab, "VARTAB changed during play");
    };
    assert!(
        screen(title, false)
            .windows(12)
            .any(|s| s == b"TEXT SWEEPER")
    );
    for game in 0..16 {
        press(&mut m, 6, 0); // Space
        press(&mut m, 4, game % 4); // Rotate through difficulty keys 1–4
        press(&mut m, 6, 0);
        let board = read_board(&m, false);
        assert_eq!(board.len(), 256);
        let mine = (0..256usize)
            .filter(|&i| board[i] & 16 != 0)
            .min_by_key(|&i| (i % 32).abs_diff(16) + (i / 32).abs_diff(3))
            .unwrap();
        let (x, y) = (mine % 32, mine / 32);
        for _ in 0..x.abs_diff(16) {
            press(&mut m, 1, if x < 16 { 0 } else { 2 }); // A or D
        }
        for _ in 0..y.abs_diff(3) {
            press(&mut m, if y < 3 { 2 } else { 1 }, 1); // W or S
        }
        press(&mut m, 6, 0);
        let lost = screen(&m, false);
        assert!(lost.windows(5).any(|s| s == b"LOSE!"));
        assert!(lost.windows(5).any(|s| s == b"(Y/N)"));
        press(&mut m, 2, 5); // Y
        assert_eq!(screen(&m, false), screen(title, false));
        assert_eq!(m.registers().sp, title.registers().sp);
        for addr in (0xf95f..0xf962).chain(0xfbae..0xfbb8) {
            assert_eq!(m.peek_memory(addr), title.peek_memory(addr));
        }
        println!("Passed LCD loss and replay {}", game + 1);
    }
}

fn main() {
    run();
    #[cfg(ml_audit)]
    ml_audit::report();
}
fn run() {
    let args: Vec<_> = env::args().collect();
    let diagnostic = args.get(6).is_some_and(|a| a == "--dev11-f8");
    let replay = args.get(6).is_some_and(|a| a == "--lcd-replay");
    let control = args.get(9).is_some_and(|a| a == "--alpha1-control");
    let gap = control || args.get(9).is_some_and(|a| a == "--directory-gap");
    let ram_size = if diagnostic || replay {
        assert_eq!(
            (&*args[1], &*args[2]),
            ("102", if replay { "0" } else { "40" })
        );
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
    let launch = if diagnostic || replay {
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
            if gap {
                assert!(replay && launch == "named" && args[7] == "32");
                // Pad the BASIC file area to match the observed FBAE.
                let mut pad = Vec::new();
                let len = (39237 - 32769 - data.len() - 4) / 2;
                for n in 1..=2u16 {
                    pad.extend_from_slice(&(0x8001 + len as u16 * n).to_le_bytes());
                    pad.extend_from_slice(&n.to_le_bytes());
                    pad.push(0x8e); // REM
                    pad.extend_from_slice(&vec![b'A'; len - 6]);
                    pad.push(0);
                }
                pad.extend_from_slice(&[0, 0]);
                import_basic(&mut m, "DEMO", &pad);
                assert_eq!(word(&m, 0xfbae), 39237);
                assert_eq!(word(&m, 39230), 0x4141);
                debug::load_ram(&mut m, 39230, &[0, 0]).unwrap();
            }
        }
        _ => panic!("expected direct, named or relocated"),
    };
    m.run_cycles(if crt { 40000000 } else { 5500000 });
    if replay {
        assert_ne!(launch, "direct", "LCD replay requires named or relocated");
        key(&mut m, 5, 7); // Down from BASIC
        key(&mut m, 5, 5); // Right to the first RAM program
        if launch == "relocated" {
            key(&mut m, 5, 5); // Skip DEMO
        }
    }
    key(&mut m, 6, 7);
    if replay {
        if control {
            // Stop at the initial CLEAR's delete call, then catch the
            // ROM rewriting the terminator before any ML has loaded.
            let limit = m.cycles() + 5_000_000;
            for pc in [0x227a, 0x0604] {
                while m.registers().pc != pc || (pc == 0x0604 && m.registers().h < 153) {
                    m.step_instruction().unwrap();
                    assert!(m.cycles() < limit, "missing ROM step {pc:04x}");
                }
                let r = m.registers();
                assert_eq!(u16::from_be_bytes([r.h, r.l]), 39235);
                if pc == 0x227a {
                    assert_eq!(u16::from_be_bytes([r.b, r.c]), 2);
                    assert_eq!(m.peek_memory(39237), 26);
                } else {
                    assert_eq!(m.peek_memory(39235), 26);
                    m.step_instruction().unwrap();
                    assert_ne!(m.peek_memory(39235), 26);
                }
            }
        }
        wait(&mut m, false);
    } else {
        m.run_cycles(2000000);
    }
    if crt {
        line(&mut m, "screen 1");
        if args[2] == "80" {
            line(&mut m, "width 80");
        }
    }
    if launch != "direct" && !replay {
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
        if diagnostic || replay {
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
    if replay {
        if gap {
            return directory_gap(&mut m, start, &data, control);
        }
        return lcd_replay(&title, start, &data);
    }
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
