    ; Append eligible cells in the clipped footprint of a revealed zero.
    ; HL points to four words: next stack address (in/out), board base,
    ; inclusive X bounds, inclusive Y bounds. Lower bounds come first.
    ; Each queued tile consumes one byte and is marked before the next scan.
    ORG 0
    PUSH H
    MOV E,M
    INX H
    MOV D,M
    PUSH D                 ; Save the stack cursor.
    INX H
    MOV E,M
    INX H
    MOV D,M
    PUSH D                 ; Save the board base.

    INX H
    MOV E,M
    INX H
    MOV A,M
    SUB E
    INR A
    MOV C,A                ; Columns per row
    INX H
    MOV D,M
    INX H
    MOV A,M
    SUB D
    INR A
    MOV B,A                ; Rows remaining

    MOV A,D
    RRC
    RRC
    RRC
    ORA E                  ; First tile ID = 32 * minY + minX
    MOV L,A
    MVI H,0
    POP D
    DAD D
    POP D                  ; HL = board cursor, DE = stack cursor
row:
    PUSH B
    PUSH H
    MOV B,A                ; Current tile ID
column:
    MOV A,M
    CPI 32                 ; Skip flags, pending tiles and revealed tiles.
skip_branch:
    JNC advance
    ORI 40H
    MOV M,A
    MOV A,B
    STAX D
    INX D
advance:
    INX H
    INR B
    DCR C
column_branch:
    JNZ column
    POP H
    MOV A,B
    POP B
    SUB C
    ADI 32                 ; ID at the start of the next row
    DCR B
done_branch:
    JZ done
    PUSH B
    LXI B,32
    DAD B
    POP B
row_branch:
    JMP row
done:
    POP H
    MOV M,E
    INX H
    MOV M,D
    RET

    DB skip_branch+1,advance,column_branch+1,column
    DB done_branch+1,done,row_branch+1,row,0
