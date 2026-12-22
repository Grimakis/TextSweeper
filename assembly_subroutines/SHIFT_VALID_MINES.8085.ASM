    ; Select the A-th eligible cell in row-major order, starting at zero.
    ; HL points to the packed board address and the next mine-list address.
    ; A mine or a protected first-click cell is ineligible (bits 4 or 6).
    ORG 0

    MOV B,A
    INR B
    MOV E,M
    INX H
    MOV D,M
    INX H
    PUSH H         ; Address of the cursor in the parameter block.
    MOV C,E        ; Low address byte for computing the selected tile ID.
    XCHG
scan:
    MOV A,M
    ANI 50H
excluded_branch:
    JNZ next_slot
    DCR B
selected_branch:
    JZ selected
next_slot:
    INX H
scan_branch:
    JMP scan

selected:
    MOV A,M
    ORI 10H
    MOV M,A
    MOV A,L
    SUB C
    POP H
    MOV E,M
    INX H
    MOV D,M
    STAX D
    INX D
    MOV M,D
    DCX H
    MOV M,E
    RET

    DB excluded_branch+1,next_slot,selected_branch+1,selected,scan_branch+1,scan,0
