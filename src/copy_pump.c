#include "copy_pump.h"

int orbissafe_copy_init(struct orbissafe_copy_pump *p, uint64_t expected,
                        unsigned char *scratch, size_t quantum, void *context,
                        orbissafe_copy_read read_chunk,
                        orbissafe_copy_write write_chunk,
                        orbissafe_copy_observe observe)
{
    if (!p)
        return -1;
    p->status = ORBISSAFE_COPY_FAILED;
    if (!scratch || quantum == 0 || quantum > ORBISSAFE_COPY_MAX_QUANTUM
        || expected > ORBISSAFE_COPY_MAX_BYTES || !read_chunk || !write_chunk
        || !observe)
        return -1;
    p->expected = expected;
    p->staged = 0;
    p->pending = 0;
    p->cursor = 0;
    p->quantum = quantum;
    p->scratch = scratch;
    p->context = context;
    p->read_chunk = read_chunk;
    p->write_chunk = write_chunk;
    p->observe = observe;
    p->status = ORBISSAFE_COPY_MORE;
    return 0;
}

enum orbissafe_copy_result orbissafe_copy_step(struct orbissafe_copy_pump *p)
{
    if (!p)
        return ORBISSAFE_COPY_FAILED;
    if (p->status != ORBISSAFE_COPY_MORE)
        return p->status;

    if (p->cursor < p->pending) {
        const size_t requested = p->pending - p->cursor;
        const unsigned char *begin = p->scratch + p->cursor;
        const ptrdiff_t count = p->write_chunk(p->context, begin, requested);
        if (count == ORBISSAFE_COPY_WOULD_BLOCK)
            return ORBISSAFE_COPY_WAIT;
        if (count <= 0 || (size_t)count > requested)
            return p->status = ORBISSAFE_COPY_FAILED;
        if (p->observe(p->context, begin, (size_t)count) != 0)
            return p->status = ORBISSAFE_COPY_FAILED;
        p->cursor += (size_t)count;
        p->staged += (uint64_t)count;
        return ORBISSAFE_COPY_MORE;
    }

    const uint64_t remain = p->expected - p->staged;
    /* Confirm EOF even when expected is zero, without writing excess input. */
    const size_t requested = remain == 0 ? 1 :
        remain < p->quantum ? (size_t)remain : p->quantum;
    const ptrdiff_t count = p->read_chunk(p->context, p->scratch, requested);
    if (count == ORBISSAFE_COPY_WOULD_BLOCK)
        return ORBISSAFE_COPY_WAIT;
    if (count < 0 || (size_t)count > requested)
        return p->status = ORBISSAFE_COPY_FAILED;
    if (remain == 0)
        return p->status = count == 0 ? ORBISSAFE_COPY_DONE : ORBISSAFE_COPY_FAILED;
    if (count == 0)
        return p->status = ORBISSAFE_COPY_FAILED;
    p->cursor = 0;
    p->pending = (size_t)count;
    return ORBISSAFE_COPY_MORE;
}
