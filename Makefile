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
