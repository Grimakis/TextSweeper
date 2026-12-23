    ; HL -> BASIC string descriptor: length, then data address.
    ; Each group has one header holding up to three pairs of high bits
    ; (5:4, 3:2, 1:0), followed by the low six bits of each byte.
    ; Symbols are biased by 35. A short group comes FIRST so the number
    ; of symbols left is divisible by four at every group boundary.
    ORG 0
    MOV A,M
    ORA A
    RZ
    MOV B,A
    INX H
    MOV A,M
    INX H
    MOV H,M
    MOV L,A
destination:
    LXI D,0
group:
    MOV A,M
    SUI 35
    MOV C,A
    INX H
    DCR B
    RZ                  ; Ignore a dangling header
next_byte:
    MOV A,C
    RLC
    RLC
    MOV C,A
    ANI 0C0H
    ADD M
    SUI 35
    STAX D
    INX D
    INX H
    DCR B
    RZ
    MOV A,B
    ANI 3
    NOP                 ; Align the first jump operand
byte_branch:
    JNZ next_byte
    NOP                 ; Align operands for BASIC integer patches
group_branch:
    JMP group
