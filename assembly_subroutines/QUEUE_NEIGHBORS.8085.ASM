    ; HL = NB%: result word, board base, X bounds, Y bounds, width, bitmap length in bytes, bitmap.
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
    INX H
    MOV A,M
    INX H
    INX H
    XTHL                   ; HL = board, stack top = bitmap
    PUSH H
    MOV L,D
    MVI H,0
    DAD H
    DAD H
    DAD H
    DAD H
    DAD H
    CPI 64
width_branch:
    JNZ add_x
    DAD H
add_x:
    MVI D,0
    DAD D
    XCHG                   ; DE = 16-bit ID
    POP H
    DAD D                  ; HL = board address
row:
    ; B remains the row count. Store the column count with it below the bitmap.
    XTHL
    PUSH B
    PUSH H
    LXI H,4
    DAD SP
    MOV A,M
    INX H
    MOV H,M
    MOV L,A
column:
    MOV A,M
    CPI 32
skip_branch:
    JNC advance
    ORI 40H
    MOV M,A
    XTHL                   ; HL = bitmap
    PUSH B
    PUSH H
    MOV H,D
    MOV L,E
    DAD H
    DAD H
    MOV C,H                ; ID / 64
    MVI B,0
    POP H
    PUSH H
    DAD B
    MOV A,E
    RRC
    RRC
    RRC
    ANI 7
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
    POP H
    POP B
    XTHL
advance:
    INX H
    INX D
    DCR C
column_branch:
    JNZ column
    POP H
    POP B
    XTHL
    DCR B
end_branch:
    JZ done
    XTHL
    DCX H
    DCX H
    MOV A,M
    INX H
    INX H
    XTHL
    PUSH B
    MOV C,A
    MVI B,0
    DAD B
    XCHG
    DAD B
    XCHG
    POP B
    MOV A,E
    SUB C
    MOV E,A
    MOV A,D
    SBI 0
    MOV D,A
row_branch:
    JMP row
done:
    POP H
take:
    POP H
    PUSH H
    MVI M,0FFH
    INX H
    MVI M,0FFH
    INX H
    MOV E,M
    INX H
    MOV D,M
    LXI B,6
    DAD B
    MOV C,M
    DAD B                  ; HL = last bitmap byte
find_byte:
    MOV A,M
    ORA A
found_branch:
    JNZ find_group
    DCX H
    DCR C
byte_branch:
    JNZ find_byte
    POP H
    RET
find_group:
    MOV A,C
    RLC
    RLC
    RLC
    DCR A
    MOV C,A                ; Highest group in this byte
    MVI B,80H
test_bit:
    MOV A,B
    ANA M
group_branch:
    JNZ scan_group
    DCR C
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
    DAD H
    DAD H
    DAD H
    MOV A,L
    ORI 7
    MOV L,A
    MOV B,H
    MOV C,L
    DAD D                  ; HL = address, BC = highest ID in group
    LXI D,0FFFFH
scan:
    MOV A,M
    ANI 40H
empty_branch:
    JZ previous
    MOV A,D
    CPI 0FFH
more_branch:
    JNZ finish
    MOV D,B
    MOV E,C
    MOV A,M
    ANI 0BFH
    MOV M,A
previous:
    MOV A,C
    DCX H
    DCX B
    ANI 7
scan_branch:
    JNZ scan
    POP B
    POP H
    MOV A,B
    CMA
    ANA M
    MOV M,A
result_branch:
    JMP result
finish:
    POP B
    POP H
result:
    POP H
    MOV M,E
    INX H
    MOV M,D
    RET
relocations:
    DB take_branch+1,take,width_branch+1,add_x,skip_branch+1,advance
    DB mask_branch+1,mask,column_branch+1,column,end_branch+1,done,row_branch+1,row
    DB found_branch+1,find_group,byte_branch+1,find_byte
    DB group_branch+1,scan_group,bit_branch+1,test_bit
    DB empty_branch+1,previous,more_branch+1,finish,scan_branch+1,scan
    DB result_branch+1,result,0
