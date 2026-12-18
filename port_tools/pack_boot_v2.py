#!/usr/bin/env python3
"""Pack a flashable boot.img (Android boot header v2) from a stock template.

Strategy: replace ONLY the kernel region and keep every other byte of the
stock boot image verbatim -- header, ramdisk, DTB area and the vendor
signature tail.  Rebuilding the header from scratch drops the signature and
the device rejects the image (observed: flashed image ignored, old kernel
kept running).

Layout of the stock k39tv1 4.14 boot.bin (header v2, page 2048):
    [0x000 .. 0x800)   header (v1 fields + v2 extension)
    [0x800 .. +ks)     kernel: gzip(Image) + padding to page
    [.. page aligned)  ramdisk (gzip), DTB area, signature tail

We locate the kernel region with header.kernel_size, splice in the new
kernel (Image.gz-dtb), page-align, append the stock tail unchanged, and patch
header.kernel_size (field @ offset 8).  Nothing else is touched, so feeding
the stock kernel back reproduces the template byte-for-byte (self-test).

Usage:
    python3 pack_boot_v2.py \
        --template port_tools/boot_template_v2.bin \
        --kernel  out/arch/arm64/boot/Image.gz-dtb \
        --out     dist/boot.img
"""
import argparse
import gzip
import struct
import sys

PAGE = 2048
KERNEL_OFF = 0x800


def page_align(n, page=PAGE):
    return ((n + page - 1) // page) * page


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--template", required=True, help="stock boot.img template (decompressed)")
    ap.add_argument("--kernel", required=True, help="new kernel blob (Image.gz-dtb or Image.gz)")
    ap.add_argument("--out", default="boot.img")
    ap.add_argument("--partition-size", type=int, default=0,
                    help="target boot partition size in bytes. When set, the "
                         "image is padded/truncated to exactly this size and "
                         "a trailing AVB footer (if present in the template) "
                         "is relocated to the end of the partition.")
    args = ap.parse_args()

    # Accept a gzip-compressed template (stored in git to save space).
    if args.template.endswith(".gz"):
        tmpl = gzip.open(args.template, "rb").read()
    else:
        tmpl = open(args.template, "rb").read()
    kernel = open(args.kernel, "rb").read()

    if tmpl[:8] != b"ANDROID!":
        sys.exit("template is not an Android bootimg")
    magic, ks, ka, rs, ra, ss, sa, tags, page = struct.unpack_from("<8s8I", tmpl, 0)
    if page != PAGE:
        sys.exit("unsupported page size %d (expected %d)" % (page, PAGE))
    hdr_ver = struct.unpack_from("<I", tmpl, 40)[0]
    if hdr_ver not in (1, 2):
        print("warning: unknown header_version %d, continuing" % hdr_ver)

    old_kend = KERNEL_OFF + page_align(ks)
    if old_kend >= len(tmpl):
        sys.exit("kernel_size field inconsistent with template size")

    # Everything after the kernel region (ramdisk + DTB + signature) is kept.
    tail = tmpl[old_kend:]

    new_ks = len(kernel)
    new_kend = KERNEL_OFF + page_align(new_ks)

    # Header: copy template's first page verbatim, patch only kernel_size.
    hdr = bytearray(tmpl[:KERNEL_OFF])
    struct.pack_into("<I", hdr, 8, new_ks)

    # The stock tail layout is: [ramdisk][DTB][signature blob][zeros][AVB footer]
    # The AVB footer must sit at the very end of the partition.  When the
    # target partition is smaller than the template, keep all real data
    # (ramdisk/DTB/signature) at its original offsets, then re-pad with zeros
    # to the target size and re-place the footer there.
    avb_footer = None
    if len(tail) >= 64 and tail[:4] == b"ANDROID!":  # unlikely; guard
        pass
    # Detect footer by the "AVBf" magic in the last 64 bytes of the template.
    if tmpl[-64:-60] == b"AVBf" or b"AVBf" in tmpl[-128:]:
        idx = tmpl.rfind(b"AVBf")
        if idx >= 0 and len(tmpl) - idx >= 60:
            avb_footer = tmpl[idx:idx + 64]

    body = bytes(hdr) + kernel + b"\x00" * (new_kend - (KERNEL_OFF + new_ks)) + tail

    if args.partition_size:
        psize = args.partition_size
        # The tail is [ramdisk][DTB][signature blob][~20MB zeros][AVB footer].
        # Strip the old footer, then trim the huge zero gulf between the
        # signature and the footer.  All real data stays byte-for-byte.
        if avb_footer is not None:
            fpos = body.rfind(b"AVBf")
            if fpos >= 0 and len(body) - fpos >= 60:
                body = body[:fpos]
        # Trim trailing zeros (the gulf), but keep page alignment.
        nz = len(body)
        while nz > 0 and body[nz - 1] == 0:
            nz -= 1
        nz = page_align(nz)
        body = body[:nz]
        if len(body) > psize:
            sys.exit("real data (%d bytes) exceeds target partition (%d)" %
                     (len(body), psize))
        body = body + b"\x00" * (psize - len(body))
        if avb_footer is not None:
            body = body[:-64] + avb_footer
        print("partition size: %d bytes, AVB footer relocated to end" % psize)

    with open(args.out, "wb") as f:
        f.write(body)

    print("template: kernel_size=%d ramdisk_size=%d header_version=%d" % (ks, rs, hdr_ver))
    print("tail (ramdisk+DTB+signature) = %d bytes, preserved verbatim" % len(tail))
    print("wrote %s (%d bytes)" % (args.out, len(body)))
    print("  kernel_size(field) = %d" % new_ks)


if __name__ == "__main__":
    main()
