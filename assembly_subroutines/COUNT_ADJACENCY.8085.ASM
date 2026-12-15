    ; A = mine count. HL points to two little-endian addresses:
    ; S%(0,0,2), then MI%(0,0). MI% holds all X words before all Y words.
    ; The count plane starts at zero. No cell can receive more than nine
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
    MOV L,A
    MVI H,0
    DAD H
    DAD D          ; HL = first Y word, DE = first X word, BC = count plane

mine:
    PUSH PSW
    LDAX D
    INX D
    INX D
    PUSH D
    MOV E,A
    MOV D,M
    INX H
    INX H
    PUSH H
    PUSH B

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
    ADD A
    MOV E,A

    ; Clip vertically, then compute the 16-bit top-left byte offset.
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
    MOV L,A
    ANI 1
    MOV H,A
    MOV A,L
    ANI 0C0H
    ORA E
    MOV L,A
    POP D
    PUSH D
    DAD D

    LXI D,60       ; A row is 64 bytes. HL advances four bytes below.
row:
    INR M          ; Increment only the low byte of each BASIC integer.
    INX H
    INX H
    INR M
    INX H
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
    POP H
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
