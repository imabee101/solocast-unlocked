; Apollo SoloCast firmware patches for HP stock 4112 (Realtek ALC4042, 8051 core).
;
; This file is the source of every code change. tools/solocast/build.py assembles it and applies it to
; the stock image. It only touches bytes that match what is written here, so a wrong image is refused.
;
;   .patch ADDR "HEX"   replace existing code; HEX is what must be there now. Shorter code is padded with NOP.
;   .free  ADDR         new code in unused flash; every byte must be FF now.
;
; Names, USB_* and VERSION_* come from identity.json. Registers are described in docs/registers.md.

; --- USB identity ------------------------------------------------------------------------------------
; Stock writes its ID into the device descriptor at C11A. Entry: DPTR = C11A, A = 0.
; A new ID keeps every system from loading the vendor driver, and every updater from recognising the mic.

.patch 3924h "04 512F 74F0 F0 A3 7407 F0 A3 748B F0"
        lcall   usb_id

.free 0DD40h
usb_id: inc     a                       ; 01
        movx    @dptr,a
        inc     dptr
        mov     a,#USB_VENDOR_HI
        movx    @dptr,a
        inc     dptr
        mov     a,#USB_VENDOR_LO
        movx    @dptr,a
        inc     dptr
        mov     a,#USB_PRODUCT_HI
        movx    @dptr,a
        inc     dptr
        mov     a,#USB_PRODUCT_LO
        movx    @dptr,a
        mov     dptr,#HS_INTERVAL       ; only used if high speed is switched on: 1 = 125 us ... 4 = 1 ms
        mov     a,#1
        movx    @dptr,a
        ret

.patch 1010h "41 12"
        .byte   VERSION_HI, VERSION_LO

; --- Audio start-up ----------------------------------------------------------------------------------
; Stock ends its codec set-up with "D285 |= 10h", a digital boost of about 10 dB. It adds no detail,
; only a lower clipping point. Leave it off, and switch on the gentle low cut stock never uses.

.patch 4B8Fh "90D285 E0 4410 F0 22"
        ljmp    audio_start
        nop
        nop
        nop
        nop
        ret

.free 0DD60h
audio_start:
        mov     dptr,#BOOST
        mov     a,#02h
        movx    @dptr,a
        mov     dptr,#LOW_CUT
        mov     a,#02h
        movx    @dptr,a
        ret

; --- Volume range ------------------------------------------------------------------------------------
; Top of the USB volume range: +4.5 dB (0480h) -> +12 dB (0C00h). Any system can bring the level back up
; by itself, and everything between stays available for headroom.

.patch 3A43h "74 04"
        mov     a,#0Ch
.patch 3A47h "74 80"
        mov     a,#00h

; --- USB packet interval -----------------------------------------------------------------------------
; Stock picks the audio packet interval from a "force full speed" setting. Ask the hardware instead, so the
; descriptor is right at either speed. Full speed: 1 ms, as stock. High speed: HS_INTERVAL for the audio endpoint.

.patch 85A8h "90C399 E0 90C3AA F0 90C113 E0 7005 90C3AA 04 F0"
        lcall   packet_interval

.free 0DD80h
packet_interval:
        mov     dptr,#EP_INTERVAL       ; keep the requested value for every other endpoint
        movx    a,@dptr
        mov     dptr,#EP_INTERVAL_USED
        movx    @dptr,a
        mov     dptr,#USB_STATE         ; bit 0 = high speed active
        movx    a,@dptr
        jnb     acc.0,full_speed
        mov     dptr,#EP_ADDRESS
        movx    a,@dptr
        xrl     a,#AUDIO_ENDPOINT
        jnz     done
        mov     dptr,#HS_INTERVAL
        movx    a,@dptr
        sjmp    store
full_speed:
        mov     a,#1
store:  mov     dptr,#EP_INTERVAL_USED
        movx    @dptr,a
done:   ret

; --- Registers and variables -------------------------------------------------------------------------
.equ LOW_CUT          0D282h
.equ BOOST            0D285h
.equ EP_ADDRESS       0C395h
.equ EP_INTERVAL      0C399h
.equ EP_INTERVAL_USED 0C3AAh
.equ HS_INTERVAL      0C5F0h             ; unused by stock; set by usb_id
.equ USB_STATE        0FA01h
.equ AUDIO_ENDPOINT   81h
