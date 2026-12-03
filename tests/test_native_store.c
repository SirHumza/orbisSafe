#define _POSIX_C_SOURCE 200809L
#include "store.h"

#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#define CHECK(expr) do { if (!(expr)) { \
    fprintf(stderr, "%s:%d: %s failed (errno=%d)\n", __FILE__, __LINE__, #expr, errno); \
    return 1; \
} } while (0)

static int exists(const char *path)
{
    struct stat st;
    return lstat(path, &st) == 0;
}

static int write_all(int fd, const char *data, size_t length)
{
    size_t off = 0;
    while (off < length) {
        ssize_t n = write(fd, data + off, length - off);
        if (n < 0 && errno == EINTR)
            continue;
        if (n <= 0)
            return -1;
        off += (size_t)n;
    }
    return 0;
}

int main(void)
{
    char tmp[128];
    char path[512];
    const char *root = tmp;
    NativeStore *store = NULL;
    int fd;
    const char manifest[] = "{\"format\":\"orbissafe-backup/2\"}";
    CHECK(snprintf(tmp, sizeof(tmp), "/tmp/orbissafe-store-%ld", (long)getpid()) > 0);
    CHECK(mkdir(root, 0700) == 0);
    CHECK(chmod(root, 0700) == 0);

    CHECK(native_store_begin(&store, root, "gen-1") == 0);
    CHECK(native_store_mkdir(store, "empty/nested") == 0);
    CHECK(native_store_mkdir(store, "empty/second") == 0);
    CHECK(native_store_mkdir(store, "EMPTY/third") < 0 && errno == EEXIST);
    fd = native_store_open_new_file(store, "save.dat");
    CHECK(fd >= 0);
    CHECK(write_all(fd, "payload", 7) == 0);
    CHECK(close(fd) == 0);
    CHECK(native_store_open_new_file(store, "SAVE.DAT") < 0 && errno == EEXIST);
    CHECK(native_store_open_new_file(store, "../escape") < 0);
    CHECK(native_store_open_new_file(store, "CON.txt") < 0);
    CHECK(native_store_open_new_file(store, "\xc3\x89.dat") < 0);
    CHECK(native_store_write_manifest(store, manifest, sizeof(manifest) - 1) == 0);
    CHECK(native_store_commit(store) == 0);
    snprintf(path, sizeof(path), "%s/gen-1/COMPLETE", root);
    CHECK(exists(path));
    snprintf(path, sizeof(path), "%s/gen-1/files/save.dat", root);
    CHECK(exists(path));
    snprintf(path, sizeof(path), "%s/gen-1/files/empty/nested", root);
    CHECK(exists(path));
    CHECK(native_store_begin(&store, root, "gen-1") < 0 && errno == EEXIST);

    {
        int dirfd = open(root, O_RDONLY | O_DIRECTORY);
        CHECK(dirfd >= 0);
        CHECK(native_store_begin_fd(&store, dirfd, "gen-fd") == 0);
        CHECK(close(dirfd) == 0); /* Store owns its duplicate, not this fd. */
        fd = native_store_open_new_file(store, "via-fd");
        CHECK(fd >= 0 && write_all(fd, "fd", 2) == 0 && close(fd) == 0);
        CHECK(native_store_write_manifest(store, manifest, sizeof(manifest) - 1) == 0);
        CHECK(native_store_commit(store) == 0);
    }
    snprintf(path, sizeof(path), "%s/gen-fd/COMPLETE", root);
    CHECK(exists(path));
    snprintf(path, sizeof(path), "%s/gen-fd/files/via-fd", root);
    CHECK(exists(path));

    CHECK(native_store_begin(&store, root, "gen-abort") == 0);
    fd = native_store_open_new_file(store, "partial");
    CHECK(fd >= 0 && close(fd) == 0);
    native_store_abort(store);
    snprintf(path, sizeof(path), "%s/gen-abort", root);
    CHECK(!exists(path));

    CHECK(native_store_begin(&store, root, "gen-no-manifest") == 0);
    CHECK(native_store_commit(store) < 0 && errno == EINVAL);
    snprintf(path, sizeof(path), "%s/gen-no-manifest", root);
    CHECK(!exists(path));

    snprintf(path, sizeof(path), "%s/occupied", root);
    CHECK(mkdir(path, 0700) == 0);
    snprintf(path, sizeof(path), "%s/occupied/keep", root);
    fd = open(path, O_CREAT | O_WRONLY, 0600);
    CHECK(fd >= 0 && close(fd) == 0);
    snprintf(path, sizeof(path), "%s/occupied", root);
    CHECK(chmod(path, 0755) == 0);
    snprintf(path, sizeof(path), "%s/occupied", root);
    CHECK(native_store_begin(&store, path, "gen") < 0 && errno == EPERM);
    snprintf(path, sizeof(path), "%s/gen-1/files/save.dat", root);
    CHECK(unlink(path) == 0);
    snprintf(path, sizeof(path), "%s/gen-1/files/empty/nested", root);
    CHECK(rmdir(path) == 0);
    snprintf(path, sizeof(path), "%s/gen-1/files/empty/second", root);
    CHECK(rmdir(path) == 0);
    snprintf(path, sizeof(path), "%s/gen-1/files/empty", root);
    CHECK(rmdir(path) == 0);
    snprintf(path, sizeof(path), "%s/gen-1/files", root);
    CHECK(rmdir(path) == 0);
    snprintf(path, sizeof(path), "%s/gen-1/manifest.json", root);
    CHECK(unlink(path) == 0);
    snprintf(path, sizeof(path), "%s/gen-1/COMPLETE", root);
    CHECK(unlink(path) == 0);
    snprintf(path, sizeof(path), "%s/gen-1", root);
    CHECK(rmdir(path) == 0);
    snprintf(path, sizeof(path), "%s/occupied/keep", root);
    CHECK(unlink(path) == 0);
    snprintf(path, sizeof(path), "%s/occupied", root);
    CHECK(rmdir(path) == 0);
    snprintf(path, sizeof(path), "%s/gen-fd/files/via-fd", root);
    CHECK(unlink(path) == 0);
    snprintf(path, sizeof(path), "%s/gen-fd/files", root);
    CHECK(rmdir(path) == 0);
    snprintf(path, sizeof(path), "%s/gen-fd/manifest.json", root);
    CHECK(unlink(path) == 0);
    snprintf(path, sizeof(path), "%s/gen-fd/COMPLETE", root);
    CHECK(unlink(path) == 0);
    snprintf(path, sizeof(path), "%s/gen-fd", root);
    CHECK(rmdir(path) == 0);
    CHECK(rmdir(root) == 0);
    puts("native store tests passed");
    return 0;
}
