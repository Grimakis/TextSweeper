    ; HL -> TS% words: board address, Floyd upper bound j, first excluded
    ; tile, exclusion width, exclusion height. Only the address needs 16 bits.
    ; A = uniform rank in [0,j], or FF for the loss iterator.
    ORG 0
    MOV E,M
    INX H
    MOV D,M
    INX H
    CPI 0FFH
loss_branch:
    JZ loss

    ; Map ranks to board IDs by skipping each protected row segment.
    ; Recheck the adjusted ID, since it may now cross the next segment.
map_rank:
    PUSH H
    INX H
    INX H
    MOV B,M
    INX H
    INX H
    MOV C,M
    INX H
    INX H
    MOV H,M
segment:
    CMP B
before_branch:
    JC mapped
    ADD C
    DCR H
last_branch:
    JZ mapped
    MOV L,A
    MOV A,B
    ADI 32
    MOV B,A
    MOV A,L
segment_branch:
    JMP segment

mapped:
    MOV L,A
    MVI H,0
    MOV B,A
    DAD D
    MOV A,M
    ANI 10H
fresh_branch:
    JZ fresh
    ; Floyd collision: earlier iterations only selected ranks below j.
    POP H
    MOV A,M
retry_branch:
    JMP map_rank

fresh:
    MOV A,M
    ORI 10H
    MOV M,A
    POP H
    INR M
    PUSH D
    MOV D,B
    MOV A,B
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
    RET

    ; On loss TS%(1) holds the previous ID (initially 255). BASIC
    ; calls exactly once per mine, so the scan ends at the last mine.
loss:
    MOV A,M
    INR A
    PUSH H
    MOV L,A
    MVI H,0
    DAD D
    MOV B,A
scan:
    MOV A,M
    ANI 10H
found_branch:
    JNZ found
    INX H
    INR B
scan_branch:
    JMP scan
found:
    POP H
    MOV M,B
    ; Return x + y * display stride in TS%(3) for BASIC PRINT @.
    INX H
    INX H
    MOV E,M         ; TS%(2) = 40 or 80
    MVI D,0
    INX H
    INX H
    PUSH H
    MOV A,B
    ANI 1FH
    MOV L,A
    MVI H,0
    MOV A,B
    RLC
    RLC
    RLC
    ANI 7
offset_done_branch:
    JZ store_offset
add_stride:
    DAD D
    DCR A
stride_branch:
    JNZ add_stride
store_offset:
    XCHG
    POP H
    MOV M,E
    INX H
    MOV M,D
    RET

relocations:
    DB loss_branch+1,loss,before_branch+1,mapped,last_branch+1,mapped
    DB segment_branch+1,segment,fresh_branch+1,fresh,retry_branch+1,map_rank
    DB x_left_branch+1,x_done,x_right_branch+1,x_done
    DB y_top_branch+1,y_done,y_bottom_branch+1,y_done
    DB third_cell_branch+1,next_row,row_branch+1,row
    DB found_branch+1,found,scan_branch+1,scan
    DB offset_done_branch+1,store_offset,stride_branch+1,add_stride,0
