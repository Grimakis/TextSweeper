    ; HL = code address, 2*A+1 = byte offset of the relocation table.
    ; The table contains operand/target offset pairs and ends with zero.
    ; BASIC sets the loop jump operand as one integer word.
    ORG 0
    MOV B,H
    MOV C,L
    MOV E,A
    MVI D,0
    DAD D
    DAD D
    INX H
next_pair:
    MOV A,M
    ORA A
    RZ
    MOV E,A
    INX H
    PUSH H
    MOV H,B
    MOV L,C
    DAD D          ; HL = address of the operand to overwrite.
    XTHL           ; HL = table cursor, stack = operand address.
    MOV E,M
    INX H
    XTHL           ; HL = operand address, stack = next table cursor.
    MOV A,C
    ADD E
    MOV M,A
    INX H
    MOV A,B
    ACI 0
    MOV M,A
    POP H
    NOP            ; Align the jump operand for a BASIC integer write.
loop_branch:
    JMP next_pair
