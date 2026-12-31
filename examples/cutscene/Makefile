FMV_DIR ?= ../../build/bundle
include $(FMV_DIR)/fmv.mk

MENU_FLAG := $(if $(filter yes,$(FMV_MENU)),-DCUTSCENE_MENU=1u,-DCUTSCENE_MENU=0u)

.PHONY: all clean
all: build/cutscene.sms

build/main.rel: main.c $(FMV_ASSET_HDR)
	mkdir -p build
	sdcc $(FMV_SDCC_FLAGS) $(MENU_FLAG) --no-std-crt0 --data-loc 0xC000 -c $< -o $@

build/cutscene.ihx: build/main.rel $(FMV_OBJECTS)
	sdcc -mz80 --sdcccall 1 --no-std-crt0 --data-loc 0xC000 $(FMV_BANK_FLAGS) -o $@ \
	    $(CRT0)/crt0_sms.rel build/main.rel $(FMV_OBJECTS) $(FMV_BANK_RELS) $(SMSLIB)/$(FMV_SMSLIB_LIB)

build/cutscene.sms: build/cutscene.ihx
	ihx2sms $< $@
	@echo "built $@ ($$(stat -c %s $@) bytes)"

clean:
	rm -rf build
