PYTHON ?= python3
.PHONY: test
test:
	PYTHONPATH=src $(PYTHON) -m unittest discover -s tests -v

CC ?= cc
PROBE_CFLAGS ?= -std=c11 -O2 -Wall -Wextra -Wpedantic -Werror

.PHONY: storage-probe storage-test
storage-probe: build/storage_probe

build/storage_probe: tools/storage_probe.c
	mkdir -p build
	$(CC) $(PROBE_CFLAGS) $< -o $@

build/storage_probe_no_link: tools/storage_probe.c
	mkdir -p build
	$(CC) $(PROBE_CFLAGS) -DORBISSAFE_TEST_NO_LINK $< -o $@

build/storage_probe_no_dirsync: tools/storage_probe.c
	mkdir -p build
	$(CC) $(PROBE_CFLAGS) -DORBISSAFE_TEST_NO_DIRSYNC $< -o $@

storage-test: build/storage_probe build/storage_probe_no_link build/storage_probe_no_dirsync
	$(PYTHON) tests/check_storage_probe.py $^

CLANG ?= clang
LLVM_NM ?= llvm-nm

.PHONY: copy-test copy-cross-check storage-cross-check
build/test_copy_pump: src/copy_pump.c src/copy_pump.h tests/test_copy_pump.c
	mkdir -p build
	$(CC) $(PROBE_CFLAGS) -Isrc src/copy_pump.c tests/test_copy_pump.c -o $@

copy-test: build/test_copy_pump
	./build/test_copy_pump

copy-cross-check:
	mkdir -p build
	$(CLANG) --target=x86_64-pc-freebsd12-elf -ffreestanding -fno-stack-protector \
		$(PROBE_CFLAGS) -c src/copy_pump.c -o build/copy_pump_orbis_abi.o
	$(LLVM_NM) --undefined-only build/copy_pump_orbis_abi.o > build/copy_pump_orbis_abi.imports
	test ! -s build/copy_pump_orbis_abi.imports

# Header-only compiler check; this does not build a PS4 executable.
FREEBSD_HEADERS ?=
storage-cross-check:
	test -f "$(FREEBSD_HEADERS)/dirent.h"
	mkdir -p build
	$(CLANG) --target=x86_64-pc-freebsd12-elf -ffreestanding -fPIC -nostdinc \
		-isystem "$(FREEBSD_HEADERS)" -isystem "$$($(CLANG) -print-resource-dir)/include" \
		$(PROBE_CFLAGS) -c tools/storage_probe.c -o build/storage_probe_orbis.o
	$(LLVM_NM) --undefined-only build/storage_probe_orbis.o > build/storage_probe_orbis.imports
	test -s build/storage_probe_orbis.imports

.PHONY: host-package
host-package: build/orbissafe.pyz

build/orbissafe.pyz: src/orbissafe.py tools/make_host_package.py
	$(PYTHON) tools/make_host_package.py src/orbissafe.py $@

.PHONY: ps4-storage-probe ps4-native-backup native-test
ps4-storage-probe: build/storage_probe.elf

build/storage_probe.elf: tools/storage_probe.c Makefile
	@test -x "$(PS4_PAYLOAD_SDK)/bin/orbis-clang" || { echo "Set PS4_PAYLOAD_SDK to the installed SDK directory" >&2; exit 1; }
	mkdir -p build
	PS4_PAYLOAD_SDK="$(PS4_PAYLOAD_SDK)" "$(PS4_PAYLOAD_SDK)/bin/orbis-clang" $(PROBE_CFLAGS) $< -lkernel_sys -o $@

native-test: build/test_native_store build/orbissafe-native-host
	./build/test_native_store
	ORBISSAFE_NATIVE_CLI=./build/orbissafe-native-host $(PYTHON) tests/test_native_acquire.py

build/test_native_store: native/store.c native/store.h tests/test_native_store.c
	mkdir -p build
	$(CC) $(PROBE_CFLAGS) -Inative native/store.c tests/test_native_store.c -o $@

build/orbissafe-native-host: native/acquire.c native/store.c native/sha256.c native/store.h native/sha256.h
	mkdir -p build
	$(CC) $(PROBE_CFLAGS) -Inative native/acquire.c native/store.c native/sha256.c -o $@

ps4-native-backup: build/orbissafe_native.elf

build/orbissafe_native.elf: native/acquire.c native/store.c native/sha256.c native/store.h native/sha256.h Makefile
	@test -x "$(PS4_PAYLOAD_SDK)/bin/orbis-clang" || { echo "Set PS4_PAYLOAD_SDK to the installed SDK directory" >&2; exit 1; }
	mkdir -p build
	PS4_PAYLOAD_SDK="$(PS4_PAYLOAD_SDK)" "$(PS4_PAYLOAD_SDK)/bin/orbis-clang" $(PROBE_CFLAGS) -Inative native/acquire.c native/store.c native/sha256.c -lkernel_sys -o $@
