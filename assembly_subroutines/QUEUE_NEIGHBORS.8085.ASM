    ; HL points to NB%(3): ID, board base, column mask, bottom row,
    ; width + 256*bitmap length, then bitmap. Three preceding words
    ; are the remaining safe count, glyph/status and PRINT position.
    ; A=0 processes the first tile. A=32 expands a blank or chord.
    ; A=49..56 just selects. Process the highest pending tile inline.
    ORG 0
    ORA A
direct_branch:
    JZ process
    PUSH H
    CPI 32
take_branch:
    JNZ take
    MOV E,M
    INX H
    MOV D,M
    INX H
    MOV C,M
    INX H
    MOV B,M
    PUSH B                 ; Board base
    INX H
    MVI C,3
    MOV A,E
    ANA M                  ; X = ID & (width-1)
left_branch:
    JZ edge
    DCX D                  ; Start one column to the left
    CMP M
middle_branch:
    JNZ rows
edge:
    DCR C                  ; Left or right edge has two columns
rows:
    INX H
    INX H
    MOV A,E
    SUB M
    INX H
    MOV A,D
    SBB M                  ; Carry if above the last row
    MVI A,2
    ACI 0
    MOV B,A
    INX H
    MOV A,E
    SUB M                  ; Try moving up one row
    MOV E,A
    MOV A,D
    SBI 0
top_branch:
    JNC start
    DCR B                  ; Top edge: undo the low-byte subtraction
    MOV A,E
    ADD M
    MOV E,A
    XRA A
start:
    MOV D,A
    INX H
    INX H
    XTHL                   ; HL = board, stack top = bitmap
    DAD D
row:
    PUSH B
column:
    MOV A,M
    CPI 32
skip_branch:
    JNC advance
    ORI 40H
    MOV M,A
    PUSH H
    PUSH B
    MOV H,D
    MOV L,E
    DAD H
    DAD H
    MOV C,H                ; ID / 64
    MVI B,0
    LXI H,6                ; Saved BC, HL and row dimensions above bitmap pointer
    DAD SP
    MOV A,M
    INX H
    MOV H,M
    MOV L,A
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
    POP B
    POP H
advance:
    INX H
    INX D
    DCR C
column_branch:
    JNZ column
    POP B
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
    SUB C                  ; Both pointers advanced C columns already
    PUSH B
    MOV C,A
    MVI B,0
    DAD B
    XCHG
    DAD B
    XCHG
    POP B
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
    LXI B,0FFFCH
    DAD B
    MOV M,A                ; Exhausted: A=0 from last bitmap byte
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
    MVI D,0FFH
scan:
    MOV A,M
    ANI 40H
empty_branch:
    JZ previous
    MOV A,D
    INR A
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
    DCX H
process:
    MOV E,M
    INX H
    MOV D,M
    INX H
    MOV C,M
    INX H
    MOV B,M
    INX H
    PUSH H                 ; Save address of column mask
    MOV H,B
    MOV L,C
    DAD D
    MOV B,H
    MOV C,L                ; BC = board + ID
    POP H
    PUSH D
    LXI D,0FFF8H
    DAD D                  ; Glyph word
    POP D
    MVI M,1
    LDAX B
    ANI 10H
    RNZ                    ; Mine: leave board and count unchanged
    LDAX B
    ORI 80H
    STAX B
    ANI 0FH
    MOV C,A
    SUI 1
    SBB A                  ; FF for blank, 00 for number
    ANI 10H
    XRI 30H
    ADD C
    MOV M,A
    DCX H
    DCX H
    MOV A,M
    SUI 1
    MOV M,A
    INX H
    MOV A,M
    SBI 0
    MOV M,A
    LXI B,9
    DAD B                  ; Column mask
    MOV A,M
    CMA
    ANA E
    LXI B,0FFFAH
    DAD B
    PUSH H                 ; Position word
    MOV L,A
    MOV H,D
    ; Both displays use a stride of 5/4 board width.
    ; Position = ID + row_start/4 + left margin.
    XRA A
    MOV A,H
    RAR
    MOV H,A
    MOV A,L
    RAR
    MOV L,A
    MOV A,H
    RAR                    ; Row start is divisible by four
    MOV H,A
    MOV A,L
    RAR
    MOV L,A
    DAD D
    LXI D,8
    DAD D
    POP B
    MOV A,L
    STAX B
    INX B
    MOV A,H
    STAX B
    RET
    NOP                    ; Relocation tables start at odd offsets
relocations:
    DB direct_branch+1,process
    DB take_branch+1,take,left_branch+1,edge,middle_branch+1,rows,top_branch+1,start,skip_branch+1,advance
    DB mask_branch+1,mask,column_branch+1,column,end_branch+1,done,row_branch+1,row
    DB found_branch+1,find_group,byte_branch+1,find_byte
    DB group_branch+1,scan_group,bit_branch+1,test_bit
    DB empty_branch+1,previous,more_branch+1,finish,scan_branch+1,scan
    DB result_branch+1,result,0
