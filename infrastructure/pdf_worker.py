"""Standalone Linux PDF text worker. Use the locked interpreter with -I -B."""

import ctypes
import errno
import io
import json
import os
import resource
import socket
import sys
from importlib.metadata import version


def _restrict() -> None:
    # Install an allowlist after loading trusted code and before reading any input.
    sec = ctypes.CDLL("libseccomp.so.2")
    sec.seccomp_init.restype = ctypes.c_void_p
    ctx = ctypes.c_void_p(sec.seccomp_init(0x00050000 | errno.EPERM))  # SCMP_ACT_ERRNO
    if not ctx:
        raise RuntimeError("Cannot initialize parser isolation")
    calls = (
        "read write readv writev close lseek fstat mmap mprotect munmap mremap madvise brk "
        "rt_sigaction rt_sigprocmask rt_sigreturn sigaltstack futex sched_yield sched_getaffinity "
        "clock_gettime gettimeofday getpid gettid getrandom getrusage sysinfo exit exit_group"
    )
    for name in calls.split():
        number = sec.seccomp_syscall_resolve_name(name.encode("ascii"))
        if number < 0 or sec.seccomp_rule_add(ctx, 0x7FFF0000, number, 0) != 0:  # SCMP_ACT_ALLOW
            raise RuntimeError("Cannot restrict parser")
    if sec.seccomp_load(ctx) != 0:
        raise RuntimeError("Cannot activate parser isolation")
    sec.seccomp_release(ctx)
    # Check the two most important denials before taking input.
    for operation in (socket.socket, lambda: os.open("/dev/null", os.O_RDONLY)):
        try:
            operation()
        except PermissionError:
            continue
        raise RuntimeError("Parser isolation check failed")


def _warmup() -> bytes:
    """The native reader loads its bundled font tables on first use."""
    names = (
        "Helvetica Helvetica-Bold Helvetica-Oblique Helvetica-BoldOblique "
        "Times-Roman Times-Bold Times-Italic Times-BoldItalic "
        "Courier Courier-Bold Courier-Oblique Courier-BoldOblique Symbol ZapfDingbats"
    ).split()
    fonts = b" ".join(b"/F%d %d 0 R" % (i, i + 5) for i in range(len(names)))
    stream = b"".join(b"BT /F%d 12 Tf 20 %d Td (A) Tj ET\n" % (i, 400 - 20*i)
                       for i in range(len(names)))
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Count 1 /Kids [3 0 R] >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << " + fonts + b" >> >> /Contents 4 0 R >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"endstream",
        *(b"<< /Type /Font /Subtype /Type1 /BaseFont /%s >>" % f.encode() for f in names),
    ]
    data = b"%PDF-1.4\n"
    offsets = b""
    for index, body in enumerate(objects, 1):
        offsets += b"%010d 00000 n \n" % len(data)
        data += b"%d 0 obj\n" % index + body + b"\nendobj\n"
    size = len(objects) + 1
    return (data + b"xref\n0 %d\n0000000000 65535 f \n" % size + offsets
            + b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (size, len(data)))


def run() -> None:
    max_bytes, max_pages, max_lines, memory, seconds, max_output = map(int, sys.argv[1:])
    for resource_id, cap in (
        (resource.RLIMIT_AS, memory), (resource.RLIMIT_CPU, seconds),
        (resource.RLIMIT_CORE, 0), (resource.RLIMIT_FSIZE, max_output),
        (resource.RLIMIT_NOFILE, 64),
    ):
        resource.setrlimit(resource_id, (cap, cap))
    from docling_parse.pdf_parser import ContentConfig, ContentLevel, DecodeConfig, DoclingPdfParser

    parser = DoclingPdfParser(loglevel="fatal")
    decode = DecodeConfig(do_char_normalization=False, keep_qpdf_warnings=True)
    config = ContentConfig(
        char_cells_content_level=ContentLevel.SKIP,
        word_cells_content_level=ContentLevel.SKIP,
        line_cells_content_level=ContentLevel.COMPUTE_AND_MATERIALIZE,
        shapes_content_level=ContentLevel.SKIP,
        bitmaps_content_level=ContentLevel.COMPUTE_AND_MATERIALIZE,
        include_bitmap_bytes=False,
    )
    result = {
        "parser": "docling-parse", "version": version("docling-parse"),
        "core_version": version("docling-core"), "ocr": False, "pages": [],
    }
    probe = parser.load(io.BytesIO(_warmup()), decode_config=decode, content_config=config)
    if not any(c.text == 'A' for _, p in probe.iterate_pages() for c in p.textline_cells):
        raise RuntimeError("Missing font resources")
    del probe
    if len(os.listdir("/proc/self/task")) != 1:
        raise RuntimeError("Expected a single parser thread")
    _restrict()
    raw = sys.stdin.buffer.read(max_bytes + 1)
    if not 0 < len(raw) <= max_bytes:
        sys.exit(10)
    doc = parser.load(io.BytesIO(raw), decode_config=decode, content_config=config)
    if not 1 <= doc.number_of_pages() <= max_pages:
        sys.exit(11)
    count = 0
    for number, page in doc.iterate_pages():
        crop = page.dimension.crop_bbox
        if page.dimension.angle != 0 or crop.coord_origin.value != "BOTTOMLEFT":
            sys.exit(12)
        lines = []
        for cell in page.textline_cells:
            if not cell.text.strip():
                continue
            count += 1
            if count > max_lines:
                sys.exit(13)
            box = cell.rect.to_bounding_box()
            if box.coord_origin != crop.coord_origin or cell.from_ocr:
                sys.exit(12)
            lines.append({"text": cell.text, "box": [box.l, box.b, box.r, box.t]})
        images = []
        for bitmap in page.bitmap_resources:
            box = bitmap.rect.to_bounding_box()
            if box.coord_origin != crop.coord_origin or len(images) >= 256:
                sys.exit(12)
            images.append([box.l, box.b, box.r, box.t])
        result["pages"].append({
            "images": images,
            # Docling gives display cells relative to the cropped page, including for
            # an offset CropBox. Keep all geometry in this same visible coordinate frame.
            "number": number, "crop": [0.0, 0.0, crop.r - crop.l, crop.t - crop.b], "lines": lines,
        })
        doc.unload_pages((number, number + 1))
    if len(result["pages"]) != doc.number_of_pages():
        sys.exit(16)
    if not count:
        sys.exit(14)
    data = json.dumps(result, allow_nan=False, ensure_ascii=False, separators=(",", ":")).encode("utf8")
    if len(data) > max_output:
        sys.exit(15)
    sys.stdout.buffer.write(data)


if __name__ == "__main__":
    try:
        run()
    except Exception:
        # A parser exception can contain source text. Only return an error class to the parent.
        sys.exit(16)
