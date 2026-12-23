    ; HL -> RR%(0) source row address, RR%(1) BASIC string descriptor address.
    ; Fill an allocated LS$ of exactly the desired width. BASIC draws it.
    ORG 0
    MOV E,M
    INX H
    MOV D,M
    INX H
    MOV A,M
    INX H
    MOV H,M
    MOV L,A
    MOV B,M
    INX H
    MOV A,M
    INX H
    MOV H,M
    MOV L,A
tile:
    LDAX D
    ORA A
revealed_branch:
    JM revealed
    ANI 20H
    MVI A,239
covered_branch:
    JZ store
    MVI A,255
flag_branch:
    JMP store
revealed:
    ANI 0FH
    ADI 48
    CPI 48
number_branch:
    JNZ store
    MVI A,32
store:
    MOV M,A
    INX H
    INX D
    DCR B
tile_branch:
    JNZ tile
    RET
    NOP                 ; Relocation tables start at odd offsets
    DB revealed_branch+1,revealed,covered_branch+1,store,flag_branch+1,store
    DB number_branch+1,store,tile_branch+1,tile,0
