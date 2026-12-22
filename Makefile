# Everything in one place. `make help` lists the targets.
STOCK   ?= stock.bin
VERSION := $(shell python3 -c "import json; print(json.load(open('firmware/identity.json'))['version'])")
IMAGE   := build/apollo-solocast-$(VERSION).bin

.PHONY: help all test test-tools test-dsp dsp firmware flash commit driver clean

help:           ## show this list
	@grep -hE '^[a-z-]+: .*##' $(MAKEFILE_LIST) | sed -E 's/:.*## /\t/' | expand -t 14

all: dsp firmware  ## build the plugin and the firmware image (needs STOCK=stock.bin)

test: test-tools test-dsp  ## run every test that needs no microphone

test-tools:     ## firmware, assembler, flasher and docs tests
	SOLOCAST_STOCK=$(wildcard $(STOCK)) python3 -m unittest discover -s tests

test-dsp:       ## signal processing and plugin tests
	cd dsp && cargo test --release --locked

dsp:            ## build the Apollo plugin and program
	cd dsp && cargo build --release --locked

firmware:       ## build the custom image from your stock image
	./solocast build $(STOCK) -o $(IMAGE)

flash: firmware  ## write the image and test it; not permanent until `make commit`
	sudo ./solocast write $(IMAGE)
	sudo ./solocast selftest

commit:         ## make the tested image permanent
	sudo ./solocast commit $(IMAGE)

driver: dsp     ## install the Linux side for this user
	driver/install.sh

clean:          ## remove build output (never touches backups/)
	rm -rf build
	cd dsp && cargo clean
