// Verify shipped APK and APEX signatures in one JVM using the build's apksig.
import com.android.apksig.ApkVerifier;
import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.util.HexFormat;

class VerifyPackages {
    public static void main(String[] args) throws Exception {
        var input = new BufferedReader(new InputStreamReader(System.in));
        var hash = MessageDigest.getInstance("SHA-256");
        for (String name; (name = input.readLine()) != null;) {
            var file = Path.of(name);
            var result = new ApkVerifier.Builder(file.toFile())
                .setMinCheckedPlatformVersion(37).setMaxCheckedPlatformVersion(37)
                .build().verify();
            if (!result.isVerified() || result.getSignerCertificates().size() != 1) {
                throw new IllegalStateException(name + " invalid signer " + result.getAllErrors());
            }
            var signer = result.getSignerCertificates().get(0);
            System.out.println(HexFormat.of().formatHex(hash.digest(signer.getEncoded())));
        }
    }
}
