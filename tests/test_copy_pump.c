#include "copy_pump.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define REQUIRE(x) do { if (!(x)) { fprintf(stderr, "check failed at line %d\n", __LINE__); exit(1); } } while (0)

struct fixture {
    unsigned char source[61];
    unsigned char target[61];
    unsigned char observed[61];
    size_t source_at, target_at, observed_at, input_length, calls, quantum;
    int wait_read, wait_write, bad_read, bad_write, zero_write, observer_error;
};

static ptrdiff_t input(void *context, unsigned char *dest, size_t request)
{
    struct fixture *f = context;
    ++f->calls;
    REQUIRE(request > 0 && request <= f->quantum);
    if (f->wait_read) {
        f->wait_read = 0;
        return ORBISSAFE_COPY_WOULD_BLOCK;
    }
    if (f->bad_read)
        return (ptrdiff_t)(request + 1U);
    size_t n = f->input_length - f->source_at;
    if (n > request) n = request;
    if (n > 5) n = 5;
    memcpy(dest, f->source + f->source_at, n);
    f->source_at += n;
    return (ptrdiff_t)n;
}

static ptrdiff_t output(void *context, const unsigned char *source, size_t request)
{
    struct fixture *f = context;
    ++f->calls;
    REQUIRE(request > 0 && request <= f->quantum);
    if (f->wait_write) {
        f->wait_write = 0;
        return ORBISSAFE_COPY_WOULD_BLOCK;
    }
    if (f->bad_write) return (ptrdiff_t)(request + 1U);
    if (f->zero_write) return 0;
    const size_t n = request < 3 ? request : 3;
    REQUIRE(f->target_at + n <= sizeof(f->target));
    memcpy(f->target + f->target_at, source, n);
    f->target_at += n;
    return (ptrdiff_t)n;
}

static int observe(void *context, const unsigned char *source, size_t n)
{
    struct fixture *f = context;
    REQUIRE(n > 0 && n <= f->quantum && f->observed_at + n <= sizeof(f->observed));
    if (f->observer_error) return 1;
    memcpy(f->observed + f->observed_at, source, n);
    f->observed_at += n;
    return 0;
}

static enum orbissafe_copy_result run(struct fixture *f, uint64_t expected)
{
    struct orbissafe_copy_pump p;
    unsigned char scratch[7];
    size_t waits = 0;
    REQUIRE(f->quantum == sizeof(scratch));
    REQUIRE(!orbissafe_copy_init(&p, expected, scratch, sizeof(scratch), f,
                                 input, output, observe));
    for (unsigned step = 0; step < 100; ++step) {
        const size_t before = f->calls, written = f->target_at;
        const enum orbissafe_copy_result r = orbissafe_copy_step(&p);
        REQUIRE(f->calls == before + 1);
        if (r == ORBISSAFE_COPY_WAIT) {
            REQUIRE(f->target_at == written);
            ++waits;
        } else if (r == ORBISSAFE_COPY_DONE || r == ORBISSAFE_COPY_FAILED) {
            REQUIRE(orbissafe_copy_step(&p) == r && f->calls == before + 1);
            if (r == ORBISSAFE_COPY_DONE)
                REQUIRE(p.staged == expected);
            if (f->input_length == sizeof(f->source) && expected == f->input_length
                && r == ORBISSAFE_COPY_DONE)
                REQUIRE(waits == 2);
            return r;
        }
    }
    REQUIRE(0);
    return ORBISSAFE_COPY_FAILED;
}

int main(void)
{
    struct fixture good = {.input_length = 61, .quantum = 7, .wait_read = 1, .wait_write = 1};
    for (size_t i = 0; i < good.input_length; ++i)
        good.source[i] = (unsigned char)(i * 13);
    REQUIRE(run(&good, good.input_length) == ORBISSAFE_COPY_DONE);
    REQUIRE(good.target_at == 61 && memcmp(good.source, good.target, 61) == 0);
    REQUIRE(good.observed_at == 61 && memcmp(good.target, good.observed, 61) == 0);
    puts("PASS: bounded slices, short transfer, observer parity and nonblocking retry");

    struct fixture empty = {.quantum = 7};
    REQUIRE(run(&empty, 0) == ORBISSAFE_COPY_DONE);
    struct fixture longer = {.input_length = 9, .quantum = 7};
    REQUIRE(run(&longer, 3) == ORBISSAFE_COPY_FAILED && longer.target_at == 3);
    struct fixture shorter = {.input_length = 9, .quantum = 7};
    REQUIRE(run(&shorter, 12) == ORBISSAFE_COPY_FAILED && shorter.target_at == 9);
    struct fixture zero = {.input_length = 1, .quantum = 7};
    REQUIRE(run(&zero, 0) == ORBISSAFE_COPY_FAILED && zero.target_at == 0);
    puts("PASS: EOF verification detects both truncation and extra input");

    struct fixture bad_in = {.input_length = 5, .quantum = 7, .bad_read = 1};
    struct fixture bad_out = {.input_length = 5, .quantum = 7, .bad_write = 1};
    struct fixture stalled = {.input_length = 5, .quantum = 7, .zero_write = 1};
    struct fixture bad_digest = {.input_length = 5, .quantum = 7, .observer_error = 1};
    REQUIRE(run(&bad_in, 5) == ORBISSAFE_COPY_FAILED && bad_in.target_at == 0);
    REQUIRE(run(&bad_out, 5) == ORBISSAFE_COPY_FAILED && bad_out.target_at == 0);
    REQUIRE(run(&stalled, 5) == ORBISSAFE_COPY_FAILED);
    REQUIRE(run(&bad_digest, 5) == ORBISSAFE_COPY_FAILED && bad_digest.observed_at == 0);
    puts("PASS: invalid callback counts and observer failures fail closed");

    struct orbissafe_copy_pump pump;
    unsigned char scratch[7];
    REQUIRE(orbissafe_copy_init(&pump, ORBISSAFE_COPY_MAX_BYTES + 1, scratch,
                               sizeof(scratch), &empty, input, output, observe) == -1);
    REQUIRE(orbissafe_copy_step(&pump) == ORBISSAFE_COPY_FAILED);
    REQUIRE(orbissafe_copy_init(&pump, 0, scratch, 0, &empty, input, output, observe) == -1);
    REQUIRE(orbissafe_copy_init(&pump, 0, scratch, ORBISSAFE_COPY_MAX_QUANTUM + 1,
                               &empty, input, output, observe) == -1);
    puts("PASS: invalid buffer and byte limits rejected before I/O");
    return 0;
}
