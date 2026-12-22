# Notice

This is an independent project. It is not made, approved or supported by HP, HyperX or Realtek. HyperX and SoloCast are
trademarks of HP Inc. and are used here only to say which microphone this works with. The Apollo name here refers to this
project's voice processing. It is not related to any other product with that name.

## No vendor code is included

The repository contains no HP or Realtek firmware, in any form: no images, no dumps, no disassembly listings. What it contains
is original code, plus the short byte sequences (2 to 19 bytes each) needed to recognise the places that are patched, and facts
learned by studying one microphone.

A built image does contain HP's code. Build it for your own microphone from your own microphone's firmware, and do not
publish it. `.gitignore` keeps images out of the repository.

## USB ID

The default ID `1209:0001` is a [pid.codes](https://pid.codes) ID reserved for private testing. It is fine on your own desk.
Do not distribute devices with it: request your own ID and set it in `firmware/identity.json`.

## Risk

Changing firmware is at your own risk and probably ends the warranty. The process here is built so that a failure can be
undone (see [docs/flashing.md](docs/flashing.md)), and it was tested on one microphone. That is not a guarantee.
