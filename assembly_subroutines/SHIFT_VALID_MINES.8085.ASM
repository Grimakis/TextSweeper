    ; Select the A-th eligible position in row-major order, starting at zero.
    ; HL points to four little-endian addresses: the pool, S%(0,0,0),
    ; the next X word in MI%, and the next Y word in MI%. The caller
    ; supplies a valid rank. An excluded or used pool word is FFFFH.
    ; BASIC relocates the jump operands listed after the code.
    ORG 0

    MOV B,A
    INR B          ; Count eligible entries through the chosen rank.
    MVI C,0FFH
    MOV E,M
    INX H
    MOV D,M
    INX H
    PUSH H         ; Address of the board pointer in the parameter block.
    XCHG
scan:
    MOV A,M        ; Valid X bytes are 0 through 31.
    CMP C
excluded_branch:
    JZ next_slot
    DCR B
selected_branch:
    JZ selected
next_slot:
    INX H
    INX H
scan_branch:
    JMP scan

selected:
    MOV E,A
    MVI M,0FFH
    INX H
    MOV D,M
    MVI M,0FFH
    POP H
    MOV C,M
    INX H
    MOV B,M
    INX H
    PUSH H         ; Address of the X cursor in the parameter block.
    PUSH D

    ; The status plane stores one word per cell, 64 bytes per row.
    MOV A,D
    RRC
    RRC
    MOV L,A
    ANI 1
    MOV H,A
    MOV A,L
    ANI 0C0H
    MOV L,A
    MOV A,E
    ADD A
    ORA L
    MOV L,A
    DAD B
    MVI M,1
    INX H
    MVI M,0

    ; Record the X word and advance its cursor.
    POP B          ; C = X, B = Y.
    POP H
    MOV E,M
    INX H
    MOV D,M
    MOV A,C
    STAX D
    INX D
    XRA A
    STAX D
    INX D
    MOV M,D
    DCX H
    MOV M,E
    INX H
    INX H

    ; Record the Y word and advance its cursor.
    MOV E,M
    INX H
    MOV D,M
    MOV A,B
    STAX D
    INX D
    XRA A
    STAX D
    INX D
    MOV M,D
    DCX H
    MOV M,E
    RET

    DB excluded_branch+1,next_slot,selected_branch+1,selected,scan_branch+1,scan,0
