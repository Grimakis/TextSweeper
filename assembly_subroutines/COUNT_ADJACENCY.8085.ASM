    ; A = mine count. HL points to two little-endian addresses:
    ; S%(0), then MI%(0). Each mine is stored as a one-byte tile ID.
    ; The count nibble starts at zero. No cell can receive more than nine
    ; increments, including a mine's contribution to its own cell.
    ; BASIC relocates the jump operands listed after the code.
    ORG 0

    ORA A
    RZ
    MOV C,M
    INX H
    MOV B,M
    INX H
    MOV E,M
    INX H
    MOV D,M

mine:
    PUSH PSW
    LDAX D
    INX D
    PUSH D
    PUSH B
    MOV D,A
    ANI 1FH
    MOV E,A
    MOV A,D
    RLC
    RLC
    RLC
    ANI 7
    MOV D,A

    ; Clip horizontally. E becomes the byte offset and C marks a third cell.
    MOV A,E
    MVI C,0
    ORA A
x_left_branch:
    JZ x_done
    DCR A
    CPI 30
x_right_branch:
    JZ x_done
    INR C
x_done:
    MOV E,A

    ; Clip vertically, then compute the top-left tile offset.
    MOV A,D
    MVI B,2
    ORA A
y_top_branch:
    JZ y_done
    DCR A
    CPI 6
y_bottom_branch:
    JZ y_done
    INR B
y_done:
    RRC
    RRC
    RRC
    MVI H,0
    ORA E
    MOV L,A
    POP D
    PUSH D
    DAD D

    LXI D,30       ; A row is 32 bytes. HL advances two bytes below.
row:
    INR M          ; Counts never exceed 9, so the state bits are preserved.
    INX H
    INR M
    INX H
    MOV A,C
    ORA A
third_cell_branch:
    JZ next_row
    INR M
next_row:
    DAD D
    DCR B
row_branch:
    JNZ row

    POP B
    POP D
    POP PSW
    DCR A
mine_branch:
    JNZ mine
    RET

    ; Operand offset and destination offset for each absolute jump.
    DB x_left_branch+1,x_done,x_right_branch+1,x_done
    DB y_top_branch+1,y_done,y_bottom_branch+1,y_done
    DB third_cell_branch+1,next_row,row_branch+1,row,mine_branch+1,mine,0
