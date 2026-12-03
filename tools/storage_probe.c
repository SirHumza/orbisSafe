/*
 * Portable host storage probe. No console I/O. It touches four synthetic
 * entries inside its own new subdirectory of a caller-provided private and
 * empty disposable directory.
 */
#if !defined(__FreeBSD__)
#if defined(__APPLE__)
#define _DARWIN_C_SOURCE
#else
#define _DEFAULT_SOURCE
#endif
#define _POSIX_C_SOURCE 200809L
#endif
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#if !defined(__FreeBSD__)
#include <sys/file.h>
#endif
#include <sys/stat.h>
#include <sys/types.h>
#include <unistd.h>

#define CHECK(expr, phase) do { if (!(expr)) { failed = (phase); goto finish; } } while (0)

static int private_empty_parent(int fd)
{
    struct stat s;
    if (fstat(fd, &s) || !S_ISDIR(s.st_mode) || s.st_uid != geteuid()
        || (s.st_mode & 0077) != 0)
        return 0;
    int copy = dup(fd);
    if (copy < 0)
        return 0;
    DIR *d = fdopendir(copy);
    if (!d) {
        close(copy);
        return 0;
    }
    int empty = 1;
    struct dirent *entry;
    errno = 0;
    while ((entry = readdir(d)) != NULL) {
        if (strcmp(entry->d_name, ".") && strcmp(entry->d_name, "..")) {
            empty = 0;
            break;
        }
    }
    const int read_ok = errno == 0;
    if (closedir(d) != 0 || !read_ok)
        return 0;
    return empty;
}

static int new_file(int dir, const char *name, char data)
{
    int fd = openat(dir, name, O_WRONLY | O_NONBLOCK | O_NOFOLLOW | O_EXCL | O_CREAT, 0600);
    if (fd < 0)
        return 0;
    const int ok = (write(fd, &data, 1) == 1 && fsync(fd) == 0);
    return close(fd) == 0 && ok;
}

static int verify_file(int dir, const char *name, char data, struct stat *info)
{
    char bytes[2] = {0, 0};
    int fd = openat(dir, name, O_RDONLY | O_NONBLOCK | O_NOFOLLOW);
    if (fd < 0)
        return 0;
    const int ok = fstat(fd, info) == 0 && S_ISREG(info->st_mode) &&
                   info->st_size == 1 && read(fd, bytes, sizeof(bytes)) == 1 &&
                   bytes[0] == data;
    return close(fd) == 0 && ok;
}

static int clear_own_entries(int dir)
{
    const char *const entries[] = {"stage", "existing", "published", "scan-lock"};
    int ok = 1;
    for (size_t i = 0; i < sizeof(entries) / sizeof(*entries); ++i) {
        if (unlinkat(dir, entries[i], 0) != 0 && errno != ENOENT)
            ok = 0;
    }
    return ok;
}

static int make_hardlink(int dir, const char *from, const char *to)
{
#ifdef ORBISSAFE_TEST_NO_LINK
    /* Fault injection only in the separately compiled test executable. */
    (void)dir;
    (void)from;
    (void)to;
    errno = EOPNOTSUPP;
    return -1;
#else
    return linkat(dir, from, dir, to, 0);
#endif
}

static int sync_directories(int child, int parent)
{
#ifdef ORBISSAFE_TEST_NO_DIRSYNC
    (void)child;
    (void)parent;
    errno = EOPNOTSUPP;
    return 0;
#else
    return fsync(child) == 0 && fsync(parent) == 0;
#endif
}

int main(int argc, char **argv)
{
    if (argc != 2) {
        puts("{\"ok\":false,\"reason\":\"EXPECTED_ONE_DISPOSABLE_PARENT\"}");
        return 2;
    }
    int parent = -1, dir = -1, first = -1, second = -1;
    int made_dir = 0, touched_dir = 0, cleanup_ok = 1;
    int file_sync = 0, hard_link = 0, no_clobber = 0, directory_sync = 0, exclusion = 0;
    const char *failed = NULL;
    char child[72] = {0};
    struct stat stage, published, existing;
    parent = open(argv[1], O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_NONBLOCK);
    CHECK(parent >= 0 && private_empty_parent(parent), "PARENT_NOT_EMPTY_AND_PRIVATE");

    /* mkdirat is exclusive. Never enter, delete or alter an existing name. */
    for (unsigned attempt = 0; attempt < 32; ++attempt) {
        const int chars = snprintf(child, sizeof(child), ".orbissafe-probe-%ld-%u",
                                   (long)getpid(), attempt);
        CHECK(chars > 0 && (size_t)chars < sizeof(child), "PROBE_NAME");
        if (mkdirat(parent, child, 0700) == 0) {
            made_dir = 1;
            break;
        }
        CHECK(errno == EEXIST, "CANNOT_CREATE_PROBE_DIRECTORY");
    }
    CHECK(made_dir, "CANNOT_CREATE_PROBE_DIRECTORY");
    dir = openat(parent, child, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_NONBLOCK);
    CHECK(dir >= 0, "CANNOT_OPEN_PROBE_DIRECTORY");
    touched_dir = 1;

    CHECK(new_file(dir, "stage", 'A') && new_file(dir, "existing", 'B'),
          "FILE_CREATE_WRITE_OR_SYNC_FAILED");
    file_sync = 1;
    CHECK(make_hardlink(dir, "stage", "published") == 0,
          "HARD_LINK_FAILED");
    CHECK(verify_file(dir, "stage", 'A', &stage) &&
          verify_file(dir, "published", 'A', &published) &&
          stage.st_dev == published.st_dev && stage.st_ino == published.st_ino &&
          stage.st_nlink == 2, "HARD_LINK_IDENTITY_FAILED");
    hard_link = 1;
    CHECK(make_hardlink(dir, "stage", "existing") == -1 && errno == EEXIST &&
          verify_file(dir, "existing", 'B', &existing) &&
          (stage.st_dev != existing.st_dev || stage.st_ino != existing.st_ino),
          "NO_CLOBBER_FAILED");
    no_clobber = 1;

    first = openat(dir, "scan-lock", O_RDWR | O_NONBLOCK | O_NOFOLLOW | O_EXCL | O_CREAT, 0600);
    CHECK(first >= 0, "LOCK_FILE_CREATE_FAILED");
    second = openat(dir, "scan-lock", O_RDWR | O_NONBLOCK | O_NOFOLLOW);
    CHECK(second >= 0 && flock(first, LOCK_EX | LOCK_NB) == 0,
          "LOCK_TAKE_FAILED");
    CHECK(flock(second, LOCK_EX | LOCK_NB) == -1 &&
          (errno == EWOULDBLOCK || errno == EAGAIN), "LOCK_EXCLUSION_FAILED");
    CHECK(flock(first, LOCK_UN) == 0 && flock(second, LOCK_EX | LOCK_NB) == 0 &&
          flock(second, LOCK_UN) == 0, "LOCK_RELEASE_FAILED");
    exclusion = 1;

    CHECK(sync_directories(dir, parent), "DIRECTORY_SYNC_FAILED");
    directory_sync = 1;

finish:
    if (second >= 0) close(second);
    if (first >= 0) close(first);
    if (dir >= 0) {
        if (touched_dir && !clear_own_entries(dir)) cleanup_ok = 0;
        close(dir);
    }
    if (made_dir && unlinkat(parent, child, AT_REMOVEDIR) != 0) cleanup_ok = 0;
    if (made_dir && directory_sync && fsync(parent) != 0) cleanup_ok = 0;
    if (parent >= 0) close(parent);
    if (!cleanup_ok && !failed) failed = "CLEANUP_FAILED";
    printf("{\"ok\":%s,\"reason\":\"%s\",\"file_sync\":%s,"
           "\"hard_link\":%s,\"no_clobber\":%s,\"directory_sync\":%s,"
           "\"lock_exclusion\":%s,\"cleanup\":%s}\n",
           failed ? "false" : "true", failed ? failed : "PASS",
           file_sync ? "true" : "false", hard_link ? "true" : "false",
           no_clobber ? "true" : "false", directory_sync ? "true" : "false",
           exclusion ? "true" : "false", cleanup_ok ? "true" : "false");
    return failed ? 2 : 0;
}
