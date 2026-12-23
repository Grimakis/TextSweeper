    ; A=0: HL is a 16-bit Floyd draw. A=1: iterate mines for loss.
    ; TS% words: board base, j, first excluded ID, exclusion width,
    ; exclusion height, packed board width and last row.
    ; BASIC writes VARPTR(TS%(0)) into the aligned operand at TS%(6).
    ORG 0
    XCHG
    LXI H,0
    MOV C,M
    INX H
    MOV B,M
    INX H
    ORA A
loss_branch:
    JNZ loss
    PUSH B
map_rank:
    PUSH H              ; j address
    INX H
    INX H
    MOV C,M
    INX H
    MOV B,M             ; BC = next excluded ID
    INX H
    MOV A,M
    INX H
    INX H
    PUSH B
    MOV B,A
    MOV C,M
    INX H
    INX H
    MOV A,M
    MOV H,B             ; excluded columns
    MOV L,C             ; protected rows
    POP B
    PUSH PSW            ; row stride
segment:
    MOV A,E
    SUB C
    MOV A,D
    SBB B
before_branch:
    JC mapped
    MOV A,E
    ADD H
    MOV E,A
    MOV A,D
    ACI 0
    MOV D,A
    DCR L
last_branch:
    JZ mapped
    POP PSW
    PUSH PSW
    ADD C
    MOV C,A
    MOV A,B
    ACI 0
    MOV B,A
segment_branch:
    JMP segment
mapped:
    POP PSW
    POP H
    POP B
    PUSH B
    PUSH H
    MOV H,B
    MOV L,C
    DAD D
    MOV A,M
    ANI 10H
fresh_branch:
    JZ fresh
    ; Collision: j is always free because all earlier draws were below j.
    POP H
    MOV E,M
    INX H
    MOV D,M
    DCX H
retry_branch:
    JMP map_rank
fresh:
    MOV A,M
    ORI 10H
    MOV M,A
    POP B
    INX SP
    INX SP
    LDAX B
    INR A
    STAX B
carry_branch:
    JNZ geometry
    INX B
    LDAX B
    INR A
    STAX B
    DCX B
geometry:
    PUSH H
    LXI H,8
    DAD B
    MOV B,M
    INX H
    MOV C,M
    POP H
    ; HL = board address, DE = ID, B = width, C = last row.
split_branch:
    CALL split
    ; D = row, E = column. Start with two columns, two rows.
    MOV A,D
    MVI D,2
    ORA A
top_branch:
    JZ horizontal
    CMP C
    PUSH PSW
    MOV A,L
    SUB B
    MOV L,A
    MOV A,H
    SBI 0
    MOV H,A
    POP PSW
bottom_branch:
    JZ horizontal
    INR D
horizontal:
    MOV A,E
    MVI E,2
    ORA A
left_branch:
    JZ prepare
    DCX H
    INR A
    CMP B
right_branch:
    JZ prepare
    INR E
prepare:
    MOV A,B
    SUB E
    MOV C,E
    MOV B,D
    MOV E,A
    MVI D,0
row:
    PUSH B
column:
    INR M
    INX H
    DCR C
column_branch:
    JNZ column
    POP B
    DAD D
    DCR B
row_branch:
    JNZ row
    RET

    ; TS%(1) = previous ID, initially -1. TS%(2) = display stride.
loss:
    PUSH H
    MOV E,M
    INX H
    MOV D,M
    MOV H,B
    MOV L,C
    DAD D
scan:
    INX D
    INX H
    MOV A,M
    ANI 10H
scan_branch:
    JZ scan
    POP H
    MOV M,E
    INX H
    MOV M,D
    INX H
    MOV C,M
    INX H
    INX H
    PUSH H              ; TS%(3) = display offset
    INX H
    INX H
    INX H
    INX H
    MOV B,M
loss_split_branch:
    CALL split
    MOV L,E
    MVI H,0
    MOV A,D
    MOV E,C
    MVI D,0
    ORA A
zero_branch:
    JZ store
stride:
    DAD D
    DCR A
stride_branch:
    JNZ stride
store:
    XCHG
    POP H
    MOV M,E
    INX H
    MOV M,D
    RET

    ; Split a 16-bit ID by 32 or 64. Preserve HL, BC.
split:
    PUSH H
    MOV H,D
    MOV L,E
    MOV A,B
    DCR A
    ANA E
    MOV E,A
    DAD H
    DAD H
    MOV A,B
    CPI 64
wide_branch:
    JZ divided
    DAD H
divided:
    MOV D,H
    POP H
    RET
relocations:
    DB loss_branch+1,loss,before_branch+1,mapped,last_branch+1,mapped
    DB segment_branch+1,segment,fresh_branch+1,fresh,retry_branch+1,map_rank
    DB carry_branch+1,geometry,split_branch+1,split,top_branch+1,horizontal
    DB bottom_branch+1,horizontal,left_branch+1,prepare,right_branch+1,prepare
    DB column_branch+1,column,row_branch+1,row,scan_branch+1,scan
    DB loss_split_branch+1,split,zero_branch+1,store,stride_branch+1,stride
    DB wide_branch+1,divided,0
