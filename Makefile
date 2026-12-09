# make setup   fetch + build the tools (rulc, rul) into .toolchain/   (once)
# make test    engine tests
# make build   -> build/RulKey.app
# make run     build and open the app
.PHONY: setup test build run clean
setup: ; @scripts/setup.sh
test:  ; @scripts/test.sh
build: ; @scripts/build.sh
run: build ; open build/RulKey.app
clean: ; rm -rf build
