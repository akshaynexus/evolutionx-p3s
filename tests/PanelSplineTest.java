/* Run by p3s-config.py with the target branch's android.util.Spline. */
import android.util.Spline;

public final class PanelSplineTest {
    private static float[] parse(String input) {
        String[] values = input.split(",");
        float[] result = new float[values.length];
        for (int i = 0; i < values.length; i++) result[i] = Float.parseFloat(values[i]);
        return result;
    }

    public static void main(String[] args) {
        int last = Integer.parseInt(args[0]);
        float[] lux = parse(args[1]);
        float[] nits = parse(args[2]);
        float[] panel = parse(args[3]);
        float[] steps = parse(args[4]);
        Spline primary = Spline.createSpline(panel, steps);
        Spline inverse = Spline.createSpline(steps, panel);
        Spline fallback = Spline.createSpline(panel, parse(args[5]));
        Spline target = Spline.createSpline(lux, nits);
        float previous = 0, previousFallback = 0;
        for (int i = 0; i <= lux[lux.length - 1]; i++) {
            float requested = target.interpolate(i);
            float level = primary.interpolate(requested);
            float backup = fallback.interpolate(requested);
            assert level > 0 && level <= 1 && level + 1e-6f >= previous : i;
            assert backup > 0 && backup <= 1 && backup + 1e-6f >= previousFallback : i;
            assert Math.abs(level - backup) * last <= 2 : "fallback at " + i + " lux";
            assert Math.abs(inverse.interpolate(level) - requested) <= 3 : "nits at " + i + " lux";
            previous = level;
            previousFallback = backup;
        }
    }
}
