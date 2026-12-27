/* Run with tests/download.sh against the patched stable Android tree. */
package org.evolution.updater.download;

import java.io.*;
import java.net.*;
import java.nio.file.*;
import java.security.MessageDigest;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicInteger;

public final class DownloadTest implements DownloadClient.DownloadCallback {
    private static final int BLOCK = 8 * 1024 * 1024;
    private static final int SIZE = 4 * BLOCK + 111;
    private static final byte[] DATA = new byte[SIZE];
    private final CountDownLatch done = new CountDownLatch(1);
    private final CountDownLatch started = new CountDownLatch(4);
    private final AtomicInteger mirrors = new AtomicInteger();
    private final Set<Long> offsets = ConcurrentHashMap.newKeySet();
    private boolean success;
    private boolean cancelled;
    private boolean invalid;
    private long expected;
    private long saved;

    public void onResponse(DownloadClient.Headers headers) {
        assert Long.parseLong(headers.get("Content-Length")) == expected;
    }
    public void onSuccess() { success = true; done.countDown(); }
    public void onFailure(boolean stopped) { cancelled = stopped; done.countDown(); }

    private URL source(boolean mirror) throws Exception {
        return new URL(null, "https://test.example/ota", new URLStreamHandler() {
            protected URLConnection openConnection(URL u) {
                return new HttpURLConnection(u) {
                    int start;
                    int end;
                    public void connect() {}
                    public void disconnect() {}
                    public boolean usingProxy() { return false; }
                    public int getResponseCode() throws IOException {
                        String[] pair = getRequestProperty("Range").substring(6).split("-");
                        start = Integer.parseInt(pair[0]);
                        end = Integer.parseInt(pair[1]);
                        offsets.add((long) start);
                        if (mirror) mirrors.incrementAndGet();
                        started.countDown();
                        // Force the first response to finish last and require four real lanes.
                        if (start == 0 && !mirror) {
                            try {
                                if (!started.await(5, TimeUnit.SECONDS)) throw new IOException("serial");
                                Thread.sleep(60);
                            } catch (InterruptedException e) { throw new IOException(e); }
                            return 503;
                        }
                        return 206;
                    }
                    public String getHeaderField(String h) {
                        return "bytes " + start + "-" + end + "/" + (invalid ? 1 : SIZE);
                    }
                    public InputStream getInputStream() {
                        int length = end - start + 1;
                        if (!mirror && start == BLOCK) length--; // truncated primary
                        return new ByteArrayInputStream(DATA, start, length);
                    }
                };
            }
        });
    }

    private DownloadClient client(File file) throws Exception {
        expected = SIZE;
        return new ParallelDownloadClient(source(false), source(true), SIZE, file,
                (total, length, speed, eta) -> {
                    assert total > saved && length == SIZE;
                    saved = total;
                }, this);
    }

    private void waitForFinish() throws Exception {
        if (!done.await(20, TimeUnit.SECONDS)) throw new AssertionError("timeout");
    }

    public static void main(String[] args) throws Exception {
        File file = new File(args[0]);
        new Random(12).nextBytes(DATA);
        String sha = HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(DATA));
        DownloadTest full = new DownloadTest();
        full.client(file).start();
        full.waitForFinish();
        assert full.success && full.saved == SIZE && full.mirrors.get() >= 2;
        assert full.started.getCount() == 0;
        ParallelDownloadClient.checkDigest(file, SIZE, sha);
        try {
            ParallelDownloadClient.checkDigest(file, SIZE, "00".repeat(32));
            throw new AssertionError("accepted bad hash");
        } catch (IOException expected) {}
        try (RandomAccessFile partial = new RandomAccessFile(file, "rw")) {
            partial.setLength(BLOCK + 31);
        }
        DownloadTest bad = new DownloadTest();
        bad.invalid = true;
        bad.client(file).resume();
        bad.waitForFinish();
        assert !bad.success && !bad.cancelled && file.length() == BLOCK + 31;
        DownloadTest resume = new DownloadTest();
        resume.client(file).resume();
        resume.waitForFinish();
        assert resume.success && resume.offsets.contains(BLOCK + 31L);
        assert resume.offsets.contains(2L * BLOCK);
        ParallelDownloadClient.checkDigest(file, SIZE, sha);
        DownloadTest pause = new DownloadTest();
        DownloadClient client = pause.client(file);
        client.start();
        assert pause.started.await(10, TimeUnit.SECONDS);
        client.cancel();
        pause.waitForFinish();
        assert pause.cancelled && !pause.success && file.length() == 0;
        System.out.println("Parallel download, retry, ordered resume, errors, cancellation and SHA-256 passed");
    }
}
