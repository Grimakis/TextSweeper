/* Headless Model 100 fixture runner using the VirtualT CPU core. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define NO_REMEM
#include "cpu.h"
#include "doins.h"

enum {
    ROM_SIZE = 0x8000, PROGRAM = 0x8001,
    BASIC_MENU = 0x585a, BASIC_ENTRY = 0x6c49, BASIC_ERROR = 0x04c5,
    BASIC_LINE_DISPATCH = 0x083a, BASIC_LINE_NUMBER = 0xf67a,
    WAIT_KEY = 0x12cb, INKEY = 0x4bea, INKEY_RETURN = 0x4bf5,
    LCD = 0xfe00, LCD_LENGTH = 320,
    KEY_COUNT = 0xffaa, KEY_BUFFER = 0xffab, SPECIAL_KEY = 0xffeb,
    DO_START = 0xfbae, CO_START = 0xfbb0, VARIABLES = 0xfbb2,
    ARRAYS = 0xfbb4, ARRAY_END = 0xfbb6,
    TIME_FUNCTION = 0x1904, CLOCK_UPDATE = 0x19a0, CLOCK_DIGITS = 0xf923,
};

volatile uchar cpu[14];
int gRomSize = ROM_SIZE;
static const int gRamBottom = ROM_SIZE;
static uchar gBaseMemory[65536], ports[256];
static uint64_t cycle_delta;
static unsigned time_reads;
static unsigned setup_line, reveal_line;
static int dump_arrays;
static uint64_t setup_start, reveal_start;

static unsigned read_word(unsigned address) {
    return gBaseMemory[address] | (gBaseMemory[address + 1] << 8);
}

static void write_word(unsigned address, unsigned value) {
    gBaseMemory[address] = value;
    gBaseMemory[address + 1] = value >> 8;
}

static void jump(unsigned address) {
    PCL = address;
    PCH = address >> 8;
}

static void out(uchar port, uchar value) {
    ports[port] = value;
}

static uchar inport(uchar port) {
    if (port == 0x82) return 0xa2;  /* Power sense ready */
    if (port == 0xe8) return 0xff;  /* No keys physically held down */
    if (port >= 0xf0) return 0x40;  /* LCD controller ready */
    if (port == 0xbb) return 2;     /* Printer ready */
    if (port == 0xb8) return 0x89;  /* Timer counter pin high */
    return ports[port];
}

static void step(void) {
    unsigned int i, j, v;
    int ins;
    if (setup_line && PC == BASIC_LINE_DISPATCH) {
        unsigned line = read_word(BASIC_LINE_NUMBER);
        if (line == setup_line && !setup_start) setup_start = cycle_delta;
        if (line == reveal_line && setup_start && !reveal_start) reveal_start = cycle_delta;
    }
    if (PC == TIME_FUNCTION) time_reads++;
    if (PC == CLOCK_UPDATE) {
        /* Feed the ROM's normal time formatter fixed clock chip digits. */
        unsigned address = read_word(SP);
        INCSP2;
        jump(address);
        cycle_delta += 10;
        return;
    }
#include "do_instruct.h"
}

static void print_hex(unsigned address, unsigned length) {
    for (unsigned i = 0; i < length; i++) printf("%02x", gBaseMemory[address + i]);
    putchar('\n');
}

static void fail(const char *message) {
    fprintf(stderr, "%s (PC=%04x, BASIC line=%u)\n", message, PC, read_word(BASIC_LINE_NUMBER));
    for (unsigned i = 0; i < LCD_LENGTH; i++) {
        unsigned chr = gBaseMemory[LCD + i];
        fputc(chr >= 32 && chr < 127 ? chr : '.', stderr);
        if (i % 40 == 39) fputc('\n', stderr);
    }
    exit(1);
}

static int waiting_for_key(void) {
    return gBaseMemory[KEY_COUNT] == 0
        && (PC == INKEY || (PC == WAIT_KEY && read_word(SP) != INKEY_RETURN));
}

static void run_to(unsigned address) {
    for (unsigned i = 0; i < 70000000; i++) {
        if (address ? PC == address : waiting_for_key()) return;
        if (PC == BASIC_ERROR) fail("BASIC error");
        step();
    }
    fail("Instruction limit reached");
}

static void queue_keys(const char *keys) {
    unsigned count = strlen(keys);
    if (count > 32) fail("Keyboard queue overflow");
    gBaseMemory[KEY_COUNT] = count;
    for (unsigned i = 0; i < count; i++) write_word(KEY_BUFFER + 2 * i, (uchar)keys[i]);
}

static void command(const char *keys) {
    queue_keys(keys);
    step();
    run_to(0);
}

static size_t read_file(const char *path, uchar *buffer, size_t capacity) {
    FILE *file = fopen(path, "rb");
    if (!file) {
        perror(path);
        exit(1);
    }
    size_t length = fread(buffer, 1, capacity, file);
    if (ferror(file) || fgetc(file) != EOF) fail("Unreadable or oversized input");
    fclose(file);
    return length;
}

static void set_file_end(unsigned end) {
    write_word(CO_START, end);
    write_word(VARIABLES, end);
    write_word(ARRAYS, end);
    write_word(ARRAY_END, end);
}

static void load_basic(const char *path) {
    size_t length = strlen(path);
    if (length >= 3 && strcmp(path + length - 3, ".DO") == 0) {
        /* Enter the text through the ROM's BASIC line editor and tokenizer. */
        static uchar data[16384];
        unsigned bytes = read_file(path, data, sizeof(data));
        char keys[33];
        unsigned count = 0;
        int pending_line = 0;
        for (unsigned i = 0; i < bytes && data[i] != 0x1a; i++) {
            if (data[i] == '\n' && i > 0 && data[i - 1] == '\r') continue;
            keys[count++] = data[i] == '\n' ? '\r' : data[i];
            pending_line = keys[count - 1] != '\r';
            if (count == 32 || !pending_line) {
                keys[count] = 0;
                command(keys);
                count = 0;
            }
        }
        if (count) {
            keys[count] = 0;
            command(keys);
        }
        if (pending_line) command("\r");
    } else {
        unsigned limit = PROGRAM + read_file(path, gBaseMemory + PROGRAM, 16384);
        unsigned line = PROGRAM;
        while (line + 1 < limit && read_word(line)) {
            unsigned next = read_word(line);
            if (next <= line || next > limit) fail("Invalid BASIC line pointer");
            line = next;
        }
        unsigned end = line + 2;
        write_word(line, 0);
        write_word(DO_START, end);
        gBaseMemory[end] = 0x1a;
        set_file_end(end + 1);
    }
}

static void set_clock(unsigned seconds) {
    for (unsigned i = 0; i < 3; i++) {
        unsigned value = i < 2 ? seconds % 60 : seconds;
        gBaseMemory[CLOCK_DIGITS + i * 2] = value % 10;
        gBaseMemory[CLOCK_DIGITS + i * 2 + 1] = value / 10;
        seconds /= 60;
    }
}

static unsigned integer_array(uchar first, uchar second) {
    unsigned end = read_word(ARRAY_END);
    for (unsigned entry = read_word(ARRAYS); entry + 5 < end;) {
        unsigned size = read_word(entry + 3);
        if (size < 3 || entry + 5 + size > end) break;
        if (gBaseMemory[entry] == 2 && gBaseMemory[entry + 1] == first
            && gBaseMemory[entry + 2] == second) {
            return entry;
        }
        entry += 5 + size;
    }
    return 0;
}

static void snapshot(void) {
    unsigned board = integer_array('S', 0);
    unsigned mines = integer_array('M', 'I');
    unsigned pool = integer_array('M', 'A');
    unsigned board_record = board ? 5 + read_word(board + 3) : 0;
    unsigned mine_record = mines ? 5 + read_word(mines + 3) : 0;
    unsigned pool_record = pool ? 5 + read_word(pool + 3) : 0;
    printf("%u %llu %u %u\n", time_reads, (unsigned long long)cycle_delta,
        board_record + mine_record + pool_record, read_word(ARRAY_END) - PROGRAM);
    print_hex(LCD, LCD_LENGTH);
    unsigned size = board ? read_word(board + 3) : 0;
    if (dump_arrays) {
        unsigned nb = integer_array('N', 'B');
        if (!board || !nb || size < 3 || read_word(nb + 3) < 3) fail("Missing game arrays");
        print_hex(board + 8, size - 3);
        print_hex(nb + 8, read_word(nb + 3) - 3);
        return;
    }
    if (size == 1543) print_hex(board + 12, 1536);
    else if (size == 259) print_hex(board + 8, 256);
    else putchar('\n');
}

static void enter_basic(void) {
    jump(0x7de7);  /* Start at the ROM's cold boot entry. */
    run_to(BASIC_MENU);
    jump(BASIC_ENTRY);
    run_to(WAIT_KEY);
}

/* Run one machine-code routine with the same A and HL arguments as BASIC CALL. */
static int call_machine_code(int argc, char **argv) {
    enum { RETURN_ADDRESS = 0xa7ff, CALL_STACK = 0xf200 };
    if (argc != 7 && argc != 8) {
        fprintf(stderr, "Usage: %s --call M100rom.bin PATCHES.bin ENTRY A HL [--lcd]\n", argv[0]);
        return 2;
    }
    if (read_file(argv[2], gBaseMemory, ROM_SIZE) != ROM_SIZE) fail("Expected a 32 KiB ROM");
    if (argc == 8) {
        if (strcmp(argv[7], "--lcd") != 0) fail("Expected --lcd");
        enter_basic();
        command("1 CLS\r");
        command("2 PRINT CHR$(27)+CHR$(86);\r");
        command("3 X$=INKEY$\r");
        command("RUN\r");
    }
    /* Each patch contains a little-endian address and length, followed by bytes. */
    static uchar patches[ROM_SIZE];
    size_t length = read_file(argv[3], patches, sizeof(patches));
    for (size_t offset = 0; offset < length;) {
        if (length - offset < 4) fail("Truncated RAM patch header");
        unsigned address = patches[offset] | (patches[offset + 1] << 8);
        unsigned count = patches[offset + 2] | (patches[offset + 3] << 8);
        offset += 4;
        if (address < ROM_SIZE || address + count > 0x10000 || count > length - offset) {
            fail("Invalid RAM patch");
        }
        memcpy(gBaseMemory + address, patches + offset, count);
        offset += count;
    }
    unsigned entry = strtoul(argv[4], NULL, 0);
    if (entry < ROM_SIZE || entry > 0xffff || entry == RETURN_ADDRESS) {
        fail("Invalid machine-code entry address");
    }
    unsigned argument = strtoul(argv[6], NULL, 0);
    A = strtoul(argv[5], NULL, 0);
    H = argument >> 8;
    L = argument;
    SPH = CALL_STACK >> 8;
    SPL = CALL_STACK & 0xff;
    write_word(CALL_STACK, RETURN_ADDRESS);
    jump(entry);
    uint64_t call_start = cycle_delta;
    run_to(RETURN_ADDRESS);
    if (SP != CALL_STACK + 2) fail("Machine-code call did not restore its stack");
    fprintf(stderr, "%llu\n", (unsigned long long)(cycle_delta - call_start));
    return fwrite(gBaseMemory + ROM_SIZE, 1, ROM_SIZE, stdout) == ROM_SIZE ? 0 : 1;
}

int main(int argc, char **argv) {
    if (argc > 1 && strcmp(argv[1], "--call") == 0) return call_machine_code(argc, argv);
    int input = 1;
    if (argc > 1 && strcmp(argv[1], "--arrays") == 0) {
        dump_arrays = 1;
        input = 2;
    } else if (argc > 7 && strcmp(argv[1], "--measure") == 0) {
        setup_line = strtoul(argv[2], NULL, 10);
        reveal_line = strtoul(argv[3], NULL, 10);
        input = 4;
    }
    if (argc < input + 4) {
        fprintf(stderr, "Usage: %s [--arrays | --measure SETUP_LINE REVEAL_LINE]"
                        " M100rom.bin PROGRAM.DO|PROGRAM.BA CLOCK_SECONDS KEYS...\n", argv[0]);
        return 2;
    }
    char *end;
    unsigned long seconds = strtoul(argv[input + 2], &end, 10);
    if (*end || seconds >= 86400) fail("Invalid clock value");
    if (read_file(argv[input], gBaseMemory, ROM_SIZE) != ROM_SIZE) fail("Expected a 32 KiB ROM");

    enter_basic();
    load_basic(argv[input + 1]);
    set_clock(seconds);
    uint64_t run_start = cycle_delta;
    command("RUN\r");
    uint64_t startup_cycles = cycle_delta - run_start;

    for (int group = input + 3; group < argc; group++) {
        for (const char *key = argv[group]; *key; key++) {
            if (*key == '%') {
                memset(gBaseMemory + LCD + 7 * 40, 0, 40);  /* Simulate a lost bottom row. */
                step();
                run_to(0);
            } else if (*key == '!') {
                gBaseMemory[SPECIAL_KEY] = 0x87;  /* F8 event from the keyboard scanner. */
                step();
                run_to(0);
            } else {
                const char input[] = {*key, 0};
                command(input);
            }
        }
        snapshot();
    }
    if (setup_line) {
        if (!setup_start || !reveal_start) fail("Benchmark did not reach both BASIC lines");
        unsigned mines = integer_array('M', 'I');
        unsigned size = mines ? read_word(mines + 3) : 0;
        fprintf(stderr, "%llu %llu %llu\n", (unsigned long long)startup_cycles,
            (unsigned long long)(reveal_start - setup_start),
            (unsigned long long)(cycle_delta - reveal_start));
        if (!mines) {
            /* List-free placement has no order to export. */
        } else if (gBaseMemory[mines + 5] == 1) {
            /* Normalize the packed list to X words followed by Y words for the benchmark. */
            unsigned board = integer_array('S', 0);
            unsigned count = 0;
            if (!board || read_word(board + 3) != 259) fail("Expected a packed board");
            for (unsigned tile = 0; tile < 256; tile++) {
                if (gBaseMemory[board + 8 + tile] & 0x10) count++;
            }
            if (size != 3 + ((count + 1) & ~1u)) fail("Invalid packed mine list size");
            for (unsigned i = 0; i < count; i++) fprintf(stderr, "%02x00", gBaseMemory[mines + 8 + i] & 31);
            for (unsigned i = 0; i < count; i++) fprintf(stderr, "%02x00", gBaseMemory[mines + 8 + i] >> 5);
        } else {
            if (gBaseMemory[mines + 5] != 2 || size <= 5 || (size - 5) % 4) fail("Invalid benchmark mine list");
            for (unsigned address = mines + 10; address < mines + 5 + size; address++) {
                fprintf(stderr, "%02x", gBaseMemory[address]);
            }
        }
        fputc('\n', stderr);
    }
}
