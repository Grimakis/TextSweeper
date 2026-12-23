    ; HL -> input x,y followed by minX,maxX,minY,maxY.
    ; BASIC patches the two upper-bound additions with 256 - max coordinate.
    ORG 0
    MVI E, 00

    ; Load X and Y from Memory
    MOV B, M
    INX H
    MOV C, M
    INX H

    ; Calculates X-Lower Bound
    MOV A, B
    MVI D, 1
    SUB D
    ADC E
    MOV M, A
    INX H

    ; Calculates X-Upper Bound
    MOV A,B
    MVI D, 225
    ADD D
    MOV A,B
    INR A
    SBB E
    MOV M, A
    INX H

    ; Calculate Y-Lower Bound
    MOV A, C
    MVI D, 1
    SUB D
    ADC E
    MOV M, A
    INX H

    ; Calculates Y-Upper Bound
    MOV A,C
    MVI D, 249
    ADD D
    MOV A,C
    INR A
    SBB E
    MOV M, A

    RET
