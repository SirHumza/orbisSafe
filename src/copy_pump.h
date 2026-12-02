#ifndef ORBISSAFE_COPY_PUMP_H
#define ORBISSAFE_COPY_PUMP_H

#include <stddef.h>
#include <stdint.h>

#define ORBISSAFE_COPY_MAX_QUANTUM ((size_t)65536)
#define ORBISSAFE_COPY_MAX_BYTES UINT64_C(17179869184)
#define ORBISSAFE_COPY_WOULD_BLOCK ((ptrdiff_t)-2)

typedef ptrdiff_t (*orbissafe_copy_read)(void *, unsigned char *, size_t);
typedef ptrdiff_t (*orbissafe_copy_write)(void *, const unsigned char *, size_t);
/* Return zero to accept the successfully staged bytes, nonzero to abort. */
typedef int (*orbissafe_copy_observe)(void *, const unsigned char *, size_t);

enum orbissafe_copy_result {
    ORBISSAFE_COPY_FAILED = -1,
    ORBISSAFE_COPY_MORE = 0,
    ORBISSAFE_COPY_WAIT = 1,
    ORBISSAFE_COPY_DONE = 2,
};

struct orbissafe_copy_pump {
    uint64_t expected;
    uint64_t staged;
    size_t pending;
    size_t cursor;
    size_t quantum;
    unsigned char *scratch;
    void *context;
    orbissafe_copy_read read_chunk;
    orbissafe_copy_write write_chunk;
    orbissafe_copy_observe observe;
    enum orbissafe_copy_result status;
};

/*
 * The caller owns scratch, callbacks and staging lifetime. Callbacks return a
 * byte count, WOULD_BLOCK, or an I/O failure (< 0); zero read means EOF, zero
 * write is a failure. The pump isn't reentrant. No state may be edited between
 * calls. The observer must consume the supplied bytes synchronously.
 */
int orbissafe_copy_init(struct orbissafe_copy_pump *, uint64_t expected,
                        unsigned char *scratch, size_t quantum, void *context,
                        orbissafe_copy_read, orbissafe_copy_write,
                        orbissafe_copy_observe);

/* At most one read or one write per call; never publishes staged output. */
enum orbissafe_copy_result orbissafe_copy_step(struct orbissafe_copy_pump *);

#endif
