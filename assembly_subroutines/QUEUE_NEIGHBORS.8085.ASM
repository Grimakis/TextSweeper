    ; HL = NB%: result word, board base, X bounds, Y bounds, four bitmap bytes.
    ; A = 1 to include the clipped footprint, 0 to take existing work only.
    ; Return the highest pending ID (or -1), clearing its queued bit.
    ORG 0
    PUSH H
    ORA A
take_branch:
    JZ take
    INX H
    INX H
    MOV E,M
    INX H
    MOV D,M
    PUSH D                 ; Board base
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
    ORA E                  ; First tile ID
    INX H
    XCHG                   ; DE = bitmap
    MOV L,A
    MVI H,0
    XTHL                   ; HL = board base, stack top = offset
    XCHG
    XTHL                   ; HL = offset, stack top = bitmap
    DAD D
    POP D
row:
    PUSH B
    PUSH H
    MOV B,A
column:
    MOV A,M
    CPI 32
skip_branch:
    JNC advance
    ORI 40H
    MOV M,A
    PUSH H
    PUSH B
    MOV A,B
    RLC
    RLC
    ANI 3                  ; Bitmap byte = ID / 64
    MOV L,A
    MVI H,0
    DAD D
    MOV A,B
    RRC
    RRC
    RRC
    ANI 7                  ; Bit = (ID / 8) modulo 8
    MOV C,A
    INR C
    MVI A,80H
mask:
    RLC
    DCR C
mask_branch:
    JNZ mask
    ORA M
    MOV M,A
    POP B
    POP H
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
    ADI 32
    DCR B
end_branch:
    JZ take
    PUSH B
    LXI B,32
    DAD B
    POP B
row_branch:
    JMP row

take:
    POP H
    PUSH H
    MVI M,0FFH
    INX H
    MVI M,0FFH
    INX H
    MOV E,M
    INX H
    MOV D,M                ; DE = board
    LXI B,8
    DAD B                  ; Last bitmap byte at NB% + 11
    MVI C,255              ; Highest tile in candidate group
    MVI B,4
find_byte:
    MOV A,M
    ORA A
found_branch:
    JNZ find_group
    DCX H
    MOV A,C
    SUI 64
    MOV C,A
    DCR B
byte_branch:
    JNZ find_byte
    POP H
    RET
find_group:
    MVI B,80H
test_bit:
    MOV A,B
    ANA M
group_branch:
    JNZ scan_group
    MOV A,C
    SUI 8
    MOV C,A
    MOV A,B
    RRC
    MOV B,A
bit_branch:
    JMP test_bit
scan_group:
    PUSH H
    PUSH B
    MOV L,C
    MVI H,0
    DAD D
    MVI B,8
    MVI D,0                ; Number of pending tiles seen
scan:
    MOV A,M
    ANI 40H
empty_branch:
    JZ previous
    MOV A,D
    ORA A
more_branch:
    JNZ finish
    INR D
    MOV E,C                ; Take the first pending tile
    MOV A,M
    ANI 0BFH
    MOV M,A
previous:
    DCX H
    DCR C
    DCR B
scan_branch:
    JNZ scan
    POP B
    POP H
    MOV A,B
    CMA
    ANA M
    MOV M,A                ; Last queued tile in this group
result_branch:
    JMP result
finish:
    POP B
    POP H
result:
    POP H
    MOV M,E
    INX H
    MVI M,0
    RET

    DB take_branch+1,take,skip_branch+1,advance,mask_branch+1,mask
    DB column_branch+1,column,end_branch+1,take,row_branch+1,row
    DB found_branch+1,find_group,byte_branch+1,find_byte
    DB group_branch+1,scan_group,bit_branch+1,test_bit
    DB empty_branch+1,previous,more_branch+1,finish,scan_branch+1,scan
    DB result_branch+1,result,0
