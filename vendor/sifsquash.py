"""Minimal read-only squashfs 4.0 reader (zlib) for inspecting a SIF image.

Usage:
  python sifsquash.py <sqfs-file> ls [path]        # list a directory
  python sifsquash.py <sqfs-file> tree > out.txt   # full recursive listing
  python sifsquash.py <sqfs-file> cat <path>       # dump a file to stdout
  python sifsquash.py <sqfs-file> extract [--strip-prefix P] <dest> <path> [<path> ...]
"""

import os
import struct
import sys
import zlib

DIR, FILE, SYMLINK, BLKDEV, CHRDEV, FIFO, SOCK, LDIR, LREG, LSYMLINK, \
    LBLKDEV, LCHRDEV, LFIFO, LSOCK = range(1, 15)

TYPES = {
    DIR: 'd', FILE: '-', SYMLINK: 'l', BLKDEV: 'b', CHRDEV: 'c', FIFO: 'p',
    SOCK: 's', LDIR: 'd', LREG: '-', LSYMLINK: 'l', LBLKDEV: 'b',
    LCHRDEV: 'c', LFIFO: 'p', LSOCK: 's',
}


class SquashFS:
    def __init__(self, path):
        self.f = open(path, 'rb')
        sb = self.f.read(96)
        (magic, self.inode_count, mkfs_time, self.block_size, self.frag_count,
         self.comp, block_log, flags, no_ids, major, minor, root_inode,
         self.bytes_used, id_table_start, xattr_id_table_start,
         self.inode_table_start, self.dir_table_start, self.frag_table_start,
         lookup_table_start) = struct.unpack('<IIIIIHHHHHHQQQQQQQQ', sb)
        assert magic == struct.unpack('<I', b'hsqs')[0], magic
        assert self.comp == 1, 'only zlib supported, got %d' % self.comp
        assert (major, minor) == (4, 0), (major, minor)
        self.root_inode_ref = root_inode
        self._blocks = {}

    # --- metadata block access -------------------------------------------
    def _block(self, pos):
        """Return (decompressed bytes, offset of next block) for metadata block at pos."""
        hit = self._blocks.get(pos)
        if hit is not None:
            return hit
        self.f.seek(pos)
        raw = self.f.read(2)
        v = struct.unpack('<H', raw)[0]
        size = v & 0x7FFF
        data = self.f.read(size)
        if not v & 0x8000:
            data = zlib.decompress(data)
        out = (data, pos + 2 + size)
        self._blocks[pos] = out
        return out

    def read_table(self, table_start, block_off, inner_off, n):
        """Read n bytes from a metadata table, transparently crossing blocks."""
        out = bytearray()
        pos = table_start + block_off
        off = inner_off
        while True:
            data, nxt = self._block(pos)
            if off < len(data):
                out += data[off:]
                pos = nxt
                break
            off -= len(data)
            pos = nxt
        while len(out) < n:
            data, pos = self._block(pos)
            out += data
        return bytes(out[:n])

    # --- inodes -----------------------------------------------------------
    def inode(self, ref):
        block = ref >> 16
        off = ref & 0xFFFF
        hdr = self.read_table(self.inode_table_start, block, off, 16)
        itype, mode, uid, gid, mtime, ino = struct.unpack('<HHHHII', hdr)
        extra = {
            DIR: 16, LDIR: 24, FILE: 16, LREG: 40,
            SYMLINK: 8, LSYMLINK: 8, BLKDEV: 8, CHRDEV: 8,
            LBLKDEV: 8, LCHRDEV: 8, FIFO: 0, LFIFO: 0, SOCK: 0, LSOCK: 0,
        }[itype]
        body = self.read_table(self.inode_table_start, block, off + 16, extra)
        d = {'type': itype, 'mode': mode, 'mtime': mtime, 'inum': ino}
        if itype == DIR:
            d['start_block'], d['nlink'], d['file_size'], d['offset'], d['parent'] = \
                struct.unpack('<IIHHI', body)
            d['file_size'] -= 3
        elif itype == LDIR:
            (d['nlink'], d['file_size'], d['start_block'], d['parent'],
             _icount, d['offset'], _xattr) = struct.unpack('<IIIIHHI', body)
            d['file_size'] -= 3
        elif itype in (FILE, LREG):
            if itype == FILE:
                (d['start_block'], d['fragment'], d['frag_offset'],
                 d['file_size']) = struct.unpack('<IIII', body)
            else:
                (d['start_block'], d['file_size'], _sparse, d['nlink'],
                 d['fragment'], d['frag_offset'],
                 _xattr) = struct.unpack('<QQQIIII', body)
        elif itype in (SYMLINK, LSYMLINK):
            _nlink, tsize = struct.unpack('<II', body)
            d['target'] = self.read_table(self.inode_table_start, block,
                                          off + 16 + 8, tsize)
        return d

    # --- directories ------------------------------------------------------
    def listdir(self, ref):
        ino = self.inode(ref)
        assert ino['type'] in (DIR, LDIR), ino
        if ino['file_size'] <= 0:
            return []
        data = self.read_table(self.dir_table_start, ino['start_block'],
                              ino['offset'], ino['file_size'])
        entries = []
        p = 0
        while p + 12 <= len(data):
            count, sblock, inum = struct.unpack('<III', data[p:p + 12])
            p += 12
            for _ in range(count + 1):
                if p + 8 > len(data):
                    return entries
                eoff, idelta, etype, nsize = struct.unpack('<HhHH', data[p:p + 8])
                p += 8
                name = data[p:p + nsize + 1]
                p += nsize + 1
                entries.append((name.decode('utf-8', 'replace'), etype,
                                (sblock << 16) | eoff))
        return entries

    def walk(self, ref, prefix=''):
        for name, etype, eref in self.listdir(ref):
            path = prefix + '/' + name
            yield path, etype, eref, self.inode(eref)
            if etype in (DIR, LDIR):
                yield from self.walk(eref, path)

    def ref_of(self, path):
        ref = self.root_inode_ref
        for part in [p for p in path.split('/') if p]:
            for name, _t, eref in self.listdir(ref):
                if name == part:
                    ref = eref
                    break
            else:
                raise KeyError(path)
        return ref

    def lookup(self, path):
        return self.inode(self.ref_of(path))

    # --- file data --------------------------------------------------------
    def _fragment(self, idx):
        per_block = 8192 // 16
        li = idx // per_block
        self.f.seek(self.frag_table_start + li * 8)
        blk = struct.unpack('<Q', self.f.read(8))[0]
        data, _ = self._block(blk)
        return struct.unpack_from('<QII', data, (idx % per_block) * 16)[:2]

    def _block_sizes(self, ref, ino, nblocks):
        if not nblocks:
            return ()
        hdr_len = 16 + (16 if ino['type'] == FILE else 40)
        raw = self.read_table(self.inode_table_start, ref >> 16,
                              (ref & 0xFFFF) + hdr_len, 4 * nblocks)
        return struct.unpack('<%dI' % nblocks, raw)

    def readfile(self, ref):
        ino = self.inode(ref)
        assert ino['type'] in (FILE, LREG), ino
        size = ino['file_size']
        if ino['fragment'] == 0xFFFFFFFF:
            nblocks = (size + self.block_size - 1) // self.block_size
            tail = 0
        else:
            nblocks = size // self.block_size
            tail = size - nblocks * self.block_size
        out = bytearray()
        pos = ino['start_block']
        for v in self._block_sizes(ref, ino, nblocks):
            bsize = v & 0xFFFFFF
            if bsize == 0:                       # sparse block
                out += b'\0' * self.block_size
                continue
            self.f.seek(pos)
            raw = self.f.read(bsize)
            pos += bsize
            out += raw if v & 0x01000000 else zlib.decompress(raw)
        if tail:
            fstart, fsize = self._fragment(ino['fragment'])
            bsize = fsize & 0xFFFFFF
            self.f.seek(fstart)
            raw = self.f.read(bsize)
            data = raw if fsize & 0x01000000 else zlib.decompress(raw)
            out += data[ino['frag_offset']:ino['frag_offset'] + tail]
        return bytes(out[:size])


SKIP_DIRS = {'.git', '__pycache__', '.ipynb_checkpoints'}
SKIP_PREFIX = ('._',)


def extract(fs, dest, src_paths, strip=''):
    """Copy files/dirs out of the image into dest, mirroring their absolute layout."""
    n_files = n_bytes = 0
    for src in src_paths:
        ref = fs.ref_of(src)
        ino = fs.inode(ref)
        if ino['type'] in (DIR, LDIR):
            items = list(fs.walk(ref, src.rstrip('/')))
        else:
            items = [(src, ino['type'], ref, ino)]
        for path, etype, eref, i in items:
            rel = path.lstrip('/')
            if strip:
                if not rel.startswith(strip.lstrip('/')):
                    raise SystemExit('cannot strip %r from %r' % (strip, path))
                rel = rel[len(strip.lstrip('/')):].lstrip('/')
            parts = rel.split('/')
            if any(p in SKIP_DIRS for p in parts) or parts[-1].startswith(SKIP_PREFIX):
                continue
            out = os.path.join(dest, rel)
            if etype in (DIR, LDIR):
                os.makedirs(out, exist_ok=True)
                continue
            os.makedirs(os.path.dirname(out) or '.', exist_ok=True)
            if etype in (SYMLINK, LSYMLINK):
                target = i['target'].decode()
                if os.path.islink(out) or os.path.exists(out):
                    os.remove(out)
                os.symlink(target, out)
                continue
            data = fs.readfile(eref)
            with open(out, 'wb') as f:
                f.write(data)
            if i['mode'] & 0o111:
                os.chmod(out, 0o755)
            n_files += 1
            n_bytes += len(data)
    print('extracted %d files (%.1f MB) into %s'
          % (n_files, n_bytes / 1048576, dest))


def main():
    img, cmd = sys.argv[1], sys.argv[2]
    fs = SquashFS(img)
    if cmd == 'ls':
        target = sys.argv[3] if len(sys.argv) > 3 else '/'
        ino = fs.lookup(target)
        if ino['type'] not in (DIR, LDIR):
            print(target, TYPES[ino['type']], ino.get('file_size'))
            return
        for name, etype, eref in sorted(fs.listdir(fs.ref_of(target))):
            i = fs.inode(eref)
            print('%s %10d %s' % (TYPES[etype], i.get('file_size', 0), name))
    elif cmd == 'tree':
        for path, etype, _ref, ino in fs.walk(fs.root_inode_ref):
            extra = ''
            if etype in (SYMLINK, LSYMLINK):
                extra = ' -> ' + ino['target'].decode('utf-8', 'replace')
            print('%s %10d %s%s' % (TYPES[etype], ino.get('file_size', 0), path, extra))
    elif cmd == 'cat':
        sys.stdout.buffer.write(fs.readfile(fs.ref_of(sys.argv[3])))
    elif cmd == 'extract':
        args = sys.argv[3:]
        strip = ''
        if args and args[0] == '--strip-prefix':
            strip = args[1]
            args = args[2:]
        extract(fs, args[0], args[1:], strip)
    else:
        raise SystemExit(__doc__)


if __name__ == '__main__':
    main()
