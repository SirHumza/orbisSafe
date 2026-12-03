#ifndef ORBISSAFE_NATIVE_STORE_H
#define ORBISSAFE_NATIVE_STORE_H

#include <stddef.h>

typedef struct NativeStore NativeStore;

/* destination must be an existing, owner-only directory. */
int native_store_begin(NativeStore **out, const char *destination,
                       const char *generation_id);
/* Takes a borrowed descriptor to an existing, owner-only directory. The store
 * duplicates it, so the caller keeps ownership of destination_fd. */
int native_store_begin_fd(NativeStore **out, int destination_fd,
                          const char *generation_id);
int native_store_mkdir(NativeStore *store, const char *relative_path);
/* Returns a caller-owned descriptor. Close it before commit. */
int native_store_open_new_file(NativeStore *store, const char *relative_path);
int native_store_write_manifest(NativeStore *store, const void *bytes,
                                size_t length);
/* Commit or abort consume the store handle. */
int native_store_commit(NativeStore *store);
void native_store_abort(NativeStore *store);

#endif
