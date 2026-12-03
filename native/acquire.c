#if defined(__APPLE__)
#define _DARWIN_C_SOURCE
#else
#define _DEFAULT_SOURCE
#endif
#define _POSIX_C_SOURCE 200809L
#include "sha256.h"
#include "store.h"

#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <limits.h>
#include <stdint.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <time.h>
#include <unistd.h>

#ifndef O_CLOEXEC
#define O_CLOEXEC 0
#endif
#ifndef O_NOFOLLOW
#define O_NOFOLLOW 0
#endif
#ifndef O_DIRECTORY
#define O_DIRECTORY 0
#endif
#ifndef AT_SYMLINK_NOFOLLOW
#define AT_SYMLINK_NOFOLLOW 0
#endif

#define MAX_ENTRIES 10000U
#define MAX_TOTAL (16ULL * 1024ULL * 1024ULL * 1024ULL)
#define MAX_MANIFEST (1024U * 1024U)
#define CHUNK 65536U
#define PATH_MAX_SAFE 1024U
#define COMPONENT_MAX 128U

typedef struct {
    char *path;
    uint64_t size;
    dev_t dev;
    ino_t ino;
    time_t mtime;
    long mtime_nsec;
    time_t ctime;
    long ctime_nsec;
    char digest[65];
} FileRecord;

typedef struct {
    char **items;
    size_t count;
    size_t capacity;
} Paths;

typedef struct {
    FileRecord *files;
    size_t file_count;
    size_t file_capacity;
    Paths directories;
    uint64_t total;
} Snapshot;

typedef struct {
    char *data;
    size_t length;
    size_t capacity;
} Buffer;

static int fail(const char *what)
{
    fprintf(stderr, "orbisSafe: %s: %s\n", what, strerror(errno));
    return -1;
}

static int valid_component(const char *s, size_t n)
{
    size_t i;
    if (!n || n > COMPONENT_MAX || (n == 1 && s[0] == '.') ||
        (n == 2 && s[0] == '.' && s[1] == '.') || s[n - 1] == '.' ||
        s[n - 1] == ' ' ||
        !((s[0] >= 'A' && s[0] <= 'Z') || (s[0] >= 'a' && s[0] <= 'z') ||
          (s[0] >= '0' && s[0] <= '9') || s[0] == '_'))
        return 0;
    for (i = 0; i < n; ++i) {
        unsigned char c = (unsigned char)s[i];
        if (!( (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') ||
               (c >= '0' && c <= '9') || c == '_' || c == '-' || c == '.' || c == ' '))
            return 0;
    }
    {
        size_t base = 0;
        while (base < n && s[base] != '.') ++base;
        if ((base == 3 && (!strncasecmp(s, "CON", 3) || !strncasecmp(s, "PRN", 3) ||
                           !strncasecmp(s, "AUX", 3) || !strncasecmp(s, "NUL", 3))) ||
            (base == 4 && (!strncasecmp(s, "COM", 3) || !strncasecmp(s, "LPT", 3)) &&
             s[3] >= '1' && s[3] <= '9'))
            return 0;
    }
    return 1;
}

static int valid_path(const char *path)
{
    const char *part = path, *slash;
    size_t depth = 0;
    if (!path || !*path || strlen(path) > PATH_MAX_SAFE)
        return 0;
    while ((slash = strchr(part, '/')) != NULL) {
        if (!valid_component(part, (size_t)(slash - part)) || ++depth >= 32)
            return 0;
        part = slash + 1;
    }
    return valid_component(part, strlen(part));
}

static int valid_id(const char *s)
{
    size_t i, n = s ? strlen(s) : 0;
    if (!n || n > 64)
        return 0;
    if (!((s[0] >= 'A' && s[0] <= 'Z') || (s[0] >= 'a' && s[0] <= 'z') ||
          (s[0] >= '0' && s[0] <= '9')))
        return 0;
    for (i = 0; i < n; ++i) {
        unsigned char c = (unsigned char)s[i];
        if (!((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') ||
              (c >= '0' && c <= '9') || c == '_' || c == '-'))
            return 0;
    }
    return 1;
}

static int reserve(void **ptr, size_t *capacity, size_t count, size_t item_size)
{
    size_t next;
    void *p;
    if (count <= *capacity)
        return 0;
    next = *capacity ? *capacity * 2 : 32;
    while (next < count) {
        if (next > SIZE_MAX / 2) { errno = ENOMEM; return -1; }
        next *= 2;
    }
    if (next > SIZE_MAX / item_size) { errno = ENOMEM; return -1; }
    p = realloc(*ptr, next * item_size);
    if (!p)
        return -1;
    *ptr = p;
    *capacity = next;
    return 0;
}

static int path_add(Paths *paths, const char *path)
{
    if (paths->count >= MAX_ENTRIES || reserve((void **)&paths->items,
            &paths->capacity, paths->count + 1, sizeof(*paths->items)) != 0)
        return -1;
    paths->items[paths->count] = strdup(path);
    if (!paths->items[paths->count])
        return -1;
    ++paths->count;
    return 0;
}

static int file_add(Snapshot *s, const char *path, const struct stat *st)
{
    FileRecord *f;
    if (s->file_count + s->directories.count >= MAX_ENTRIES ||
        st->st_size < 0 || (uint64_t)st->st_size > MAX_TOTAL - s->total ||
        reserve((void **)&s->files, &s->file_capacity, s->file_count + 1,
                sizeof(*s->files)) != 0)
        return -1;
    f = &s->files[s->file_count];
    memset(f, 0, sizeof(*f));
    f->path = strdup(path);
    if (!f->path)
        return -1;
    f->size = (uint64_t)st->st_size;
    f->dev = st->st_dev;
    f->ino = st->st_ino;
    f->mtime = st->st_mtime;
#if defined(__APPLE__)
    f->mtime_nsec = st->st_mtimespec.tv_nsec;
    f->ctime = st->st_ctimespec.tv_sec;
    f->ctime_nsec = st->st_ctimespec.tv_nsec;
#else
    f->mtime_nsec = st->st_mtim.tv_nsec;
    f->ctime = st->st_ctim.tv_sec;
    f->ctime_nsec = st->st_ctim.tv_nsec;
#endif
    s->total += f->size;
    ++s->file_count;
    return 0;
}

static long stat_mtime_nsec(const struct stat *st)
{
#if defined(__APPLE__)
    return st->st_mtimespec.tv_nsec;
#else
    return st->st_mtim.tv_nsec;
#endif
}

static long stat_ctime_nsec(const struct stat *st)
{
#if defined(__APPLE__)
    return st->st_ctimespec.tv_nsec;
#else
    return st->st_ctim.tv_nsec;
#endif
}

static int join_path(char *out, size_t cap, const char *prefix, const char *name)
{
    int n = snprintf(out, cap, "%s%s%s", prefix, *prefix ? "/" : "", name);
    if (n < 0 || (size_t)n >= cap || !valid_path(out)) { errno = ENAMETOOLONG; return -1; }
    return 0;
}

static int scan_dir(int dirfd, const char *prefix, Snapshot *s)
{
    DIR *dir;
    struct dirent *entry;
    struct stat st;
    int copy = openat(dirfd, ".", O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    if (copy < 0)
        return -1;
    dir = fdopendir(copy);
    if (!dir) { int e = errno; close(copy); errno = e; return -1; }
    for (;;) {
        char relative[PATH_MAX_SAFE + 1];
        int child;
        errno = 0;
        entry = readdir(dir);
        if (!entry) {
            if (errno) { int e = errno; closedir(dir); errno = e; return -1; }
            break;
        }
        if (!strcmp(entry->d_name, ".") || !strcmp(entry->d_name, ".."))
            continue;
        if (!valid_component(entry->d_name, strlen(entry->d_name)) ||
            join_path(relative, sizeof(relative), prefix, entry->d_name) != 0 ||
            fstatat(dirfd, entry->d_name, &st, AT_SYMLINK_NOFOLLOW) != 0) {
            int e = errno ? errno : EINVAL; closedir(dir); errno = e; return -1;
        }
        if (S_ISDIR(st.st_mode)) {
            if (path_add(&s->directories, relative) != 0) { int e = errno; closedir(dir); errno = e; return -1; }
            child = openat(dirfd, entry->d_name, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
            if (child < 0 || scan_dir(child, relative, s) != 0) {
                int e = errno; if (child >= 0) close(child); closedir(dir); errno = e; return -1;
            }
            close(child);
        } else if (S_ISREG(st.st_mode)) {
            if (file_add(s, relative, &st) != 0) { int e = errno; closedir(dir); errno = e; return -1; }
        } else {
            closedir(dir); errno = EINVAL; return -1;
        }
    }
    return closedir(dir);
}

static int cmp_string(const void *a, const void *b)
{
    return strcmp(*(char *const *)a, *(char *const *)b);
}

static int cmp_file(const void *a, const void *b)
{
    return strcmp(((const FileRecord *)a)->path, ((const FileRecord *)b)->path);
}

static void snapshot_free(Snapshot *s)
{
    size_t i;
    for (i = 0; i < s->file_count; ++i) free(s->files[i].path);
    for (i = 0; i < s->directories.count; ++i) free(s->directories.items[i]);
    free(s->files); free(s->directories.items); memset(s, 0, sizeof(*s));
}

static int snapshot(int rootfd, Snapshot *s)
{
    struct stat st;
    memset(s, 0, sizeof(*s));
    if (scan_dir(rootfd, "", s) != 0)
        goto error;
    qsort(s->files, s->file_count, sizeof(*s->files), cmp_file);
    qsort(s->directories.items, s->directories.count, sizeof(char *), cmp_string);
    if (s->file_count + s->directories.count == 0) { errno = EINVAL; goto error; }
    if (fstat(rootfd, &st) != 0) goto error;
    return 0;
error:
    snapshot_free(s);
    return -1;
}

static int same_dir(int a, int b)
{
    struct stat x, y;
    return fstat(a, &x) == 0 && fstat(b, &y) == 0 &&
           x.st_dev == y.st_dev && x.st_ino == y.st_ino;
}

static int is_ancestor(int ancestor, int child)
{
    int current = dup(child), parent, depth;
    if (current < 0) return -1;
    for (depth = 0; depth < 1024; ++depth) {
        if (same_dir(ancestor, current)) { close(current); return 1; }
        parent = openat(current, "..", O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
        if (parent < 0) { int e = errno; close(current); errno = e; return -1; }
        if (same_dir(parent, current)) { close(parent); close(current); return 0; }
        close(current);
        current = parent;
    }
    close(current); errno = ELOOP; return -1;
}

static int paths_overlap(int source, int destination)
{
    int a = is_ancestor(source, destination);
    int b;
    if (a != 0) return a;
    b = is_ancestor(destination, source);
    return b;
}

static int same_snapshot(const Snapshot *a, const Snapshot *b)
{
    size_t i;
    if (a->file_count != b->file_count || a->directories.count != b->directories.count)
        return 0;
    for (i = 0; i < a->file_count; ++i) {
        const FileRecord *x = &a->files[i], *y = &b->files[i];
        if (strcmp(x->path, y->path) || x->size != y->size || x->dev != y->dev ||
            x->ino != y->ino || x->mtime != y->mtime || x->mtime_nsec != y->mtime_nsec ||
            x->ctime != y->ctime || x->ctime_nsec != y->ctime_nsec)
            return 0;
    }
    for (i = 0; i < a->directories.count; ++i)
        if (strcmp(a->directories.items[i], b->directories.items[i])) return 0;
    return 1;
}

static int open_relative(int rootfd, const char *path)
{
    char copy[PATH_MAX_SAFE + 1], *p, *slash;
    int fd = dup(rootfd), next;
    if (fd < 0 || strlen(path) > PATH_MAX_SAFE) { if (fd >= 0) close(fd); errno = EINVAL; return -1; }
    strcpy(copy, path);
    p = copy;
    while ((slash = strchr(p, '/')) != NULL) {
        *slash = '\0';
        next = openat(fd, p, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
        close(fd);
        if (next < 0) return -1;
        fd = next;
        p = slash + 1;
    }
    next = openat(fd, p, O_RDONLY | O_NONBLOCK | O_NOFOLLOW | O_CLOEXEC);
    close(fd);
    if (next < 0) return -1;
    return next;
}

static void hex_digest(const BYTE *hash, char out[65])
{
    static const char digits[] = "0123456789abcdef";
    size_t i;
    for (i = 0; i < 32; ++i) { out[i * 2] = digits[hash[i] >> 4]; out[i * 2 + 1] = digits[hash[i] & 15]; }
    out[64] = '\0';
}

static int hash_source_file(int source_root, FileRecord *record)
{
    unsigned char buffer[CHUNK], hash[32];
    SHA256_CTX ctx;
    struct stat before, after;
    uint64_t count = 0;
    int in = open_relative(source_root, record->path);
    if (in < 0) return -1;
    if (fstat(in, &before) != 0 || !S_ISREG(before.st_mode) ||
        before.st_dev != record->dev || before.st_ino != record->ino ||
        (uint64_t)before.st_size != record->size || before.st_mtime != record->mtime ||
        stat_mtime_nsec(&before) != record->mtime_nsec || before.st_ctime != record->ctime ||
        stat_ctime_nsec(&before) != record->ctime_nsec) { close(in); errno = ESTALE; return -1; }
    sha256_init(&ctx);
    for (;;) {
        ssize_t n = read(in, buffer, sizeof(buffer));
        if (n < 0 && errno == EINTR) continue;
        if (n < 0) { int e = errno; close(in); errno = e; return -1; }
        if (n == 0) break;
        count += (uint64_t)n;
        if (count > record->size) { close(in); errno = ESTALE; return -1; }
        sha256_update(&ctx, buffer, (size_t)n);
    }
    if (fstat(in, &after) != 0 || count != record->size || before.st_dev != after.st_dev ||
        before.st_ino != after.st_ino || before.st_size != after.st_size ||
        before.st_mtime != after.st_mtime || stat_mtime_nsec(&before) != stat_mtime_nsec(&after) ||
        before.st_ctime != after.st_ctime || stat_ctime_nsec(&before) != stat_ctime_nsec(&after)) {
        close(in); errno = ESTALE; return -1;
    }
    close(in);
    sha256_final(&ctx, hash);
    hex_digest(hash, record->digest);
    return 0;
}

static int copy_file(int source_root, int output, const FileRecord *record)
{
    unsigned char buffer[CHUNK], hash[32];
    SHA256_CTX ctx;
    struct stat before, after;
    uint64_t count = 0;
    int in = open_relative(source_root, record->path);
    if (in < 0) return -1;
    if (fstat(in, &before) != 0 || !S_ISREG(before.st_mode) ||
        before.st_dev != record->dev || before.st_ino != record->ino ||
        (uint64_t)before.st_size != record->size || before.st_mtime != record->mtime ||
        stat_mtime_nsec(&before) != record->mtime_nsec || before.st_ctime != record->ctime ||
        stat_ctime_nsec(&before) != record->ctime_nsec) { close(in); errno = ESTALE; return -1; }
    sha256_init(&ctx);
    for (;;) {
        ssize_t n = read(in, buffer, sizeof(buffer));
        size_t off = 0;
        if (n < 0 && errno == EINTR) continue;
        if (n < 0) { int e = errno; close(in); errno = e; return -1; }
        if (n == 0) break;
        count += (uint64_t)n;
        if (count > record->size) { close(in); errno = ESTALE; return -1; }
        sha256_update(&ctx, buffer, (size_t)n);
        while (off < (size_t)n) {
            ssize_t w = write(output, buffer + off, (size_t)n - off);
            if (w < 0 && errno == EINTR) continue;
            if (w <= 0) { int e = w == 0 ? EIO : errno; close(in); errno = e; return -1; }
            off += (size_t)w;
        }
    }
    if (fstat(in, &after) != 0 || count != record->size || before.st_dev != after.st_dev ||
        before.st_ino != after.st_ino || before.st_size != after.st_size ||
        before.st_mtime != after.st_mtime || stat_mtime_nsec(&before) != stat_mtime_nsec(&after) ||
        before.st_ctime != after.st_ctime || stat_ctime_nsec(&before) != stat_ctime_nsec(&after)) {
        close(in); errno = ESTALE; return -1;
    }
    close(in);
    sha256_final(&ctx, hash);
    {
        char actual[65];
        hex_digest(hash, actual);
        if (strcmp(actual, record->digest) != 0) { errno = ESTALE; return -1; }
    }
    return 0;
}

static int buffer_reserve(Buffer *b, size_t extra)
{
    size_t need, cap;
    char *p;
    if (extra > SIZE_MAX - b->length - 1) { errno = ENOMEM; return -1; }
    need = b->length + extra + 1;
    if (need <= b->capacity) return 0;
    cap = b->capacity ? b->capacity : 1024;
    while (cap < need) {
        if (cap > SIZE_MAX / 2) { errno = ENOMEM; return -1; }
        cap *= 2;
    }
    if (cap > MAX_MANIFEST + 1) { errno = EFBIG; return -1; }
    p = realloc(b->data, cap);
    if (!p) return -1;
    b->data = p; b->capacity = cap;
    return 0;
}

static int append(Buffer *b, const char *s)
{
    size_t n = strlen(s);
    if (buffer_reserve(b, n) != 0) return -1;
    memcpy(b->data + b->length, s, n + 1); b->length += n; return 0;
}

static int make_manifest(const Snapshot *s, const char *console, const char *user,
                         const char *title, Buffer *out)
{
    char number[32];
    size_t i;
#define ADD(x) do { if (append(out, (x)) != 0) return -1; } while (0)
    ADD("{\"console\":\""); ADD(console); ADD("\",\"directories\":[");
    for (i = 0; i < s->directories.count; ++i) {
        if (i) { ADD(","); }
        ADD("\""); ADD(s->directories.items[i]); ADD("\"");
    }
    ADD("],\"files\":[");
    for (i = 0; i < s->file_count; ++i) {
        const FileRecord *f = &s->files[i];
        if (i) { ADD(","); }
        ADD("{\"path\":\""); ADD(f->path); ADD("\",\"sha256\":\"");
        ADD(f->digest); ADD("\",\"size\":");
        snprintf(number, sizeof(number), "%" PRIu64, f->size); ADD(number); ADD("}");
    }
    ADD("],\"format\":\"orbissafe-backup/2\",\"title\":\""); ADD(title);
    ADD("\",\"user\":\""); ADD(user); ADD("\"}");
#undef ADD
    return 0;
}

static int mkdir_tree(NativeStore *store, const Paths *dirs)
{
    size_t i;
    for (i = 0; i < dirs->count; ++i)
        if (native_store_mkdir(store, dirs->items[i]) != 0) return -1;
    return 0;
}

static int readback_file(int destfd, const char *generation, const FileRecord *record)
{
    char path[PATH_MAX_SAFE + 128];
    int n = snprintf(path, sizeof(path), "%s/files/%s", generation, record->path);
    int fd;
    FileRecord check = *record;
    unsigned char buffer[CHUNK], hash[32];
    SHA256_CTX ctx;
    uint64_t count = 0;
    struct stat st;
    if (n < 0 || (size_t)n >= sizeof(path)) { errno = ENAMETOOLONG; return -1; }
    fd = open_relative(destfd, path);
    if (fd < 0) return -1;
    if (fstat(fd, &st) != 0 || !S_ISREG(st.st_mode)) { close(fd); errno = EINVAL; return -1; }
    sha256_init(&ctx);
    for (;;) {
        ssize_t r = read(fd, buffer, sizeof(buffer));
        if (r < 0 && errno == EINTR) continue;
        if (r < 0) { int e = errno; close(fd); errno = e; return -1; }
        if (r == 0) break;
        count += (uint64_t)r;
        if (count > record->size) { close(fd); errno = EIO; return -1; }
        sha256_update(&ctx, buffer, (size_t)r);
    }
    close(fd);
    sha256_final(&ctx, hash);
    hex_digest(hash, check.digest);
    if (count != record->size || strcmp(check.digest, record->digest)) { errno = EIO; return -1; }
    return 0;
}

static int readback_directory(int destfd, const char *generation, const char *relative)
{
    char path[PATH_MAX_SAFE + 128];
    struct stat st;
    int n = snprintf(path, sizeof(path), "%s/files/%s", generation, relative);
    int fd;
    if (n < 0 || (size_t)n >= sizeof(path)) { errno = ENAMETOOLONG; return -1; }
    fd = open_relative(destfd, path);
    if (fd < 0) return -1;
    if (fstat(fd, &st) != 0 || !S_ISDIR(st.st_mode)) { close(fd); errno = EINVAL; return -1; }
    return close(fd);
}

static int verify_existing(int destfd, const char *generation,
                           const Snapshot *snapshot, const Buffer *manifest)
{
    char path[PATH_MAX_SAFE + 128];
    struct stat st;
    unsigned char buf[CHUNK];
    size_t off = 0;
    int fd, n;
    size_t i;
    n = snprintf(path, sizeof(path), "%s/COMPLETE", generation);
    if (n < 0 || (size_t)n >= sizeof(path)) { errno = ENAMETOOLONG; return -1; }
    fd = open_relative(destfd, path);
    if (fd < 0) return -1;
    if (fstat(fd, &st) != 0 || !S_ISREG(st.st_mode) || st.st_size != 0) {
        close(fd); errno = EINVAL; return -1;
    }
    close(fd);
    n = snprintf(path, sizeof(path), "%s/manifest.json", generation);
    if (n < 0 || (size_t)n >= sizeof(path)) { errno = ENAMETOOLONG; return -1; }
    fd = open_relative(destfd, path);
    if (fd < 0) return -1;
    if (fstat(fd, &st) != 0 || !S_ISREG(st.st_mode) ||
        (uint64_t)st.st_size != manifest->length) {
        close(fd); errno = EINVAL; return -1;
    }
    while (off < manifest->length) {
        ssize_t r = read(fd, buf, sizeof(buf));
        if (r < 0 && errno == EINTR) continue;
        if (r <= 0 || (size_t)r > manifest->length - off ||
            memcmp(buf, manifest->data + off, (size_t)r) != 0) {
            int e = r < 0 ? errno : EINVAL; close(fd); errno = e; return -1;
        }
        off += (size_t)r;
    }
    {
        unsigned char extra;
        ssize_t r;
        do { r = read(fd, &extra, 1); } while (r < 0 && errno == EINTR);
        close(fd);
        if (r != 0) { errno = EINVAL; return -1; }
    }
    for (i = 0; i < snapshot->file_count; ++i)
        if (readback_file(destfd, generation, &snapshot->files[i]) != 0) return -1;
    for (i = 0; i < snapshot->directories.count; ++i)
        if (readback_directory(destfd, generation, snapshot->directories.items[i]) != 0) return -1;
    return 0;
}

static int acquire_fds(int sourcefd, int destfd, const char *console,
                       const char *user, const char *title)
{
    Snapshot before = {0}, after = {0};
    Buffer manifest = {0};
    NativeStore *store = NULL;
    unsigned char snapshot_hash[32];
    SHA256_CTX ctx;
    char generation[65];
    size_t i;
    int result = -1;
    {
        int overlap = paths_overlap(sourcefd, destfd);
        if (overlap != 0) {
            if (overlap > 0) errno = EINVAL;
            fail("source and destination overlap"); goto done;
        }
    }
    if (snapshot(sourcefd, &before) != 0) { fail("scan source"); goto done; }
    for (i = 0; i < before.file_count; ++i) {
        if (hash_source_file(sourcefd, &before.files[i]) != 0) { fail("hash source file"); goto done; }
    }
    snapshot_free(&after);
    if (snapshot(sourcefd, &after) != 0 || !same_snapshot(&before, &after)) {
        errno = ESTALE; fail("source tree changed during scan"); goto done;
    }
    if (make_manifest(&before, console, user, title, &manifest) != 0) { fail("build manifest"); goto done; }
    sha256_init(&ctx); sha256_update(&ctx, (const BYTE *)manifest.data, manifest.length); sha256_final(&ctx, snapshot_hash);
    hex_digest(snapshot_hash, generation);
    if (native_store_begin_fd(&store, destfd, generation) != 0) {
        if (errno == EEXIST && verify_existing(destfd, generation, &before, &manifest) == 0) {
            printf("backup verified: generation=%s files=%lu dirs=%lu bytes=%" PRIu64 " (existing)\n",
                   generation, (unsigned long)before.file_count,
                   (unsigned long)before.directories.count, before.total);
            fflush(stdout);
            result = 0;
            goto done;
        }
        fail("begin generation"); goto done;
    }
    if (mkdir_tree(store, &before.directories) != 0) { fail("create backup directories"); goto abort; }
    for (i = 0; i < before.file_count; ++i) {
        int out = native_store_open_new_file(store, before.files[i].path);
        if (out < 0 || copy_file(sourcefd, out, &before.files[i]) != 0) {
            int e = errno; if (out >= 0) close(out); errno = e; fail("copy source file"); goto abort;
        }
        if (close(out) != 0) { fail("close backup file"); goto abort; }
    }
    snapshot_free(&after);
    if (snapshot(sourcefd, &after) != 0 || !same_snapshot(&before, &after)) {
        errno = ESTALE; fail("source tree changed during copy"); goto abort;
    }
    for (i = 0; i < before.file_count; ++i) {
        if (readback_file(destfd, generation, &before.files[i]) != 0) { fail("readback verification"); goto abort; }
    }
    for (i = 0; i < before.directories.count; ++i) {
        if (readback_directory(destfd, generation, before.directories.items[i]) != 0) { fail("directory readback verification"); goto abort; }
    }
    if (native_store_write_manifest(store, manifest.data, manifest.length) != 0) { fail("write manifest"); goto abort; }
    if (native_store_commit(store) != 0) { store = NULL; fail("commit generation"); goto done; }
    store = NULL;
    printf("backup verified: generation=%s files=%lu dirs=%lu bytes=%" PRIu64 "\n",
           generation, (unsigned long)before.file_count,
           (unsigned long)before.directories.count, before.total);
    fflush(stdout);
    result = 0;
    goto done;
abort:
    native_store_abort(store); store = NULL;
done:
    if (store) native_store_abort(store);
    snapshot_free(&before); snapshot_free(&after); free(manifest.data);
    return result;
}

static int acquire(const char *source, const char *destination, const char *console,
                   const char *user, const char *title)
{
    int sourcefd, destfd, result;
    sourcefd = open(source, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    if (sourcefd < 0) return fail("open source directory");
    destfd = open(destination, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    if (destfd < 0) { int e = errno; close(sourcefd); errno = e; return fail("open destination directory"); }
    result = acquire_fds(sourcefd, destfd, console, user, title);
    close(sourcefd);
    close(destfd);
    return result;
}

static int account_component(const char *s)
{
    size_t i, n = s ? strlen(s) : 0;
    if (n != 8 && n != 16) return 0;
    for (i = 0; i < n; ++i)
        if (!((s[i] >= '0' && s[i] <= '9') ||
              (s[i] >= 'a' && s[i] <= 'f') || (s[i] >= 'A' && s[i] <= 'F')))
            return 0;
    return 1;
}

static int title_component(const char *s)
{
    size_t i;
    if (!s || strlen(s) != 9) return 0;
    for (i = 0; i < 4; ++i)
        if (!((s[i] >= 'A' && s[i] <= 'Z') || (s[i] >= 'a' && s[i] <= 'z')))
            return 0;
    for (; i < 9; ++i)
        if (!(s[i] >= '0' && s[i] <= '9')) return 0;
    return 1;
}

static int discover_exports(const char *root)
{
    int rootfd = open(root, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    int rootcopy;
    DIR *accounts;
    struct dirent *account;
    if (rootfd < 0) return fail("open selected export root");
    rootcopy = openat(rootfd, ".", O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    if (rootcopy < 0) { int e = errno; close(rootfd); errno = e; return fail("read export root"); }
    accounts = fdopendir(rootcopy);
    if (!accounts) { int e = errno; close(rootcopy); close(rootfd); errno = e; return fail("read export root"); }
    puts("account_id\ttitle_id\tsource_directory");
    while ((account = readdir(accounts)) != NULL) {
        struct stat st;
        int accountfd, titlecopy;
        DIR *titles;
        struct dirent *title;
        if (!account_component(account->d_name) ||
            fstatat(rootfd, account->d_name, &st, AT_SYMLINK_NOFOLLOW) != 0 || !S_ISDIR(st.st_mode))
            continue;
        accountfd = openat(rootfd, account->d_name, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
        if (accountfd < 0) continue;
        titlecopy = openat(accountfd, ".", O_RDONLY | O_DIRECTORY | O_CLOEXEC);
        if (titlecopy < 0) { close(accountfd); continue; }
        titles = fdopendir(titlecopy);
        if (!titles) { close(titlecopy); close(accountfd); continue; }
        while ((title = readdir(titles)) != NULL) {
            int n;
            if (!title_component(title->d_name) ||
                fstatat(accountfd, title->d_name, &st, AT_SYMLINK_NOFOLLOW) != 0 || !S_ISDIR(st.st_mode))
                continue;
            n = printf("%s\t%s\t%s/%s/%s\n", account->d_name, title->d_name,
                       root, account->d_name, title->d_name);
            if (n < 0) { closedir(titles); close(accountfd); closedir(accounts); close(rootfd); return fail("write discovery results"); }
        }
        closedir(titles);
        close(accountfd);
    }
    if (ferror(stdout)) { closedir(accounts); close(rootfd); errno = EIO; return fail("write discovery results"); }
    closedir(accounts);
    close(rootfd);
    return 0;
}

static int capture_export(const char *root, const char *account, const char *title,
                          const char *destination, const char *console)
{
    int rootfd, accountfd, sourcefd, destfd, result;
    if (!account_component(account) || !title_component(title) || !valid_id(console)) {
        errno = EINVAL; return fail("invalid export selection or console label");
    }
    rootfd = open(root, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    if (rootfd < 0) return fail("open selected export root");
    accountfd = openat(rootfd, account, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    close(rootfd);
    if (accountfd < 0) return fail("open selected account export");
    sourcefd = openat(accountfd, title, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    close(accountfd);
    if (sourcefd < 0) return fail("open selected title export");
    destfd = open(destination, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    if (destfd < 0) { int e = errno; close(sourcefd); errno = e; return fail("open destination directory"); }
    result = acquire_fds(sourcefd, destfd, console, account, title);
    close(sourcefd);
    close(destfd);
    return result;
}

static volatile sig_atomic_t watch_stop;

static void stop_watch(int signal_number)
{
    (void)signal_number;
    watch_stop = 1;
}

static int watch_source(const char *source, const char *destination, const char *console,
                        const char *user, const char *title, unsigned int interval)
{
    struct sigaction action;
    memset(&action, 0, sizeof(action));
    action.sa_handler = stop_watch;
    sigemptyset(&action.sa_mask);
    if (sigaction(SIGINT, &action, NULL) != 0 || sigaction(SIGTERM, &action, NULL) != 0)
        return fail("install watch signal handlers");
    while (!watch_stop) {
        struct timespec delay = {(time_t)interval, 0};
        if (acquire(source, destination, console, user, title) != 0)
            return 1;
        while (!watch_stop) {
            if (nanosleep(&delay, &delay) == 0) break;
            if (errno != EINTR) return fail("wait for next capture");
        }
    }
    puts("watch stopped");
    return 0;
}

static int parse_interval(const char *text, unsigned int *interval)
{
    char *end;
    unsigned long value;
    errno = 0;
    value = strtoul(text, &end, 10);
    if (errno || *text == '\0' || *end != '\0' || value < 1 || value > 3600)
        return 0;
    *interval = (unsigned int)value;
    return 1;
}

int main(int argc, char **argv)
{
    unsigned int interval;
    if (argc == 3 && strcmp(argv[1], "discover") == 0)
        return discover_exports(argv[2]) == 0 ? 0 : 1;
    if (argc == 7 && strcmp(argv[1], "capture-export") == 0)
        return capture_export(argv[2], argv[3], argv[4], argv[5], argv[6]) == 0 ? 0 : 1;
    if (argc == 8 && strcmp(argv[1], "watch") == 0 && parse_interval(argv[7], &interval)) {
        if (!valid_id(argv[4]) || !valid_id(argv[5]) || !valid_id(argv[6]))
            return 2;
        return watch_source(argv[2], argv[3], argv[4], argv[5], argv[6], interval);
    }
    if (argc == 6 && valid_id(argv[3]) && valid_id(argv[4]) && valid_id(argv[5]))
        return acquire(argv[1], argv[2], argv[3], argv[4], argv[5]) == 0 ? 0 : 1;
    fprintf(stderr,
            "usage:\n  %s SOURCE_DIR DESTINATION CONSOLE_ID USER_ID TITLE_ID\n"
            "  %s discover EXPORT_ROOT\n"
            "  %s capture-export EXPORT_ROOT ACCOUNT_ID TITLE_ID DESTINATION CONSOLE_ID\n"
            "  %s watch SOURCE_DIR DESTINATION CONSOLE_ID USER_ID TITLE_ID INTERVAL_SECONDS\n",
            argv[0], argv[0], argv[0], argv[0]);
    return 2;
}
