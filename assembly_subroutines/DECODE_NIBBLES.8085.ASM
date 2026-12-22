    ; HL points to a BASIC string descriptor: length, then data address.
    ; Each input byte is encoded as two letters A through P, high nibble first.
    ; BASIC fills the destination and loop operands as integer words.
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
next_byte:
    MOV A,M
    SUI 65
    RLC
    RLC
    RLC
    RLC
    MOV C,A
    INX H
    MOV A,M
    SUI 65
    ORA C
    STAX D
    INX H
    INX D
    DCR B
    DCR B
    NOP            ; Align the jump operand for a BASIC integer write.
loop_branch:
    JNZ next_byte
    RET
