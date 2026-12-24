"""Pure helpers of viewer.view_widget (no OpenGL context needed)."""
import os
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np  # noqa: E402

from openapi_xpanel.viewer import view_widget  # noqa: E402
from openapi_xpanel.viewer.view_widget import (  # noqa: E402
    choose_pyopengl_platform,
    describe_unavailable,
    gl_unavailable_reason,
    probe_opengl,
    height_colors,
    intensity_colors,
    make_gradient,
    pose_matrix,
)


class PyOpenGLPlatformTest(unittest.TestCase):
    def test_xcb_uses_glx_even_in_a_wayland_session(self):
        env = {"XDG_SESSION_TYPE": "wayland"}
        self.assertEqual(choose_pyopengl_platform("xcb", env), "glx")
        self.assertEqual(env["PYOPENGL_PLATFORM"], "glx")

    def test_wayland_uses_egl(self):
        for name in ("wayland", "wayland-egl"):
            env = {}
            self.assertEqual(choose_pyopengl_platform(name, env), "egl")

    def test_other_platforms_untouched(self):
        for name in ("offscreen", "minimal", "", None):
            env = {}
            self.assertIsNone(choose_pyopengl_platform(name, env))
            self.assertNotIn("PYOPENGL_PLATFORM", env)

    def test_user_value_is_never_overridden(self):
        env = {"PYOPENGL_PLATFORM": "osmesa"}
        self.assertIsNone(choose_pyopengl_platform("xcb", env))
        self.assertEqual(env["PYOPENGL_PLATFORM"], "osmesa")


class GlAvailabilityTest(unittest.TestCase):
    def test_offscreen_and_minimal_are_unavailable(self):
        self.assertIn("offscreen", gl_unavailable_reason("offscreen"))
        self.assertIn("minimal", gl_unavailable_reason("minimal"))


class FakeFormat:
    def __init__(self, major, minor):
        self._v = (major, minor)

    def majorVersion(self):
        return self._v[0]

    def minorVersion(self):
        return self._v[1]


def fake_context_class(create=True, valid=True, current=True, gles=False, version=(4, 5)):
    """A QOpenGLContext look-alike with the answers of one driver situation."""
    class FakeContext:
        done = 0

        def create(self):
            return create

        def isValid(self):
            return valid

        def format(self):
            return FakeFormat(*version)

        def makeCurrent(self, _surface):
            return current

        def isOpenGLES(self):
            return gles

        def doneCurrent(self):
            FakeContext.done += 1
    return FakeContext


class FakeSurface:
    def __init__(self, valid=True):
        self._valid = valid

    def setFormat(self, _fmt):
        pass

    def create(self):
        pass

    def isValid(self):
        return self._valid


class ProbeTest(unittest.TestCase):
    """B-1 / E-1: the throw-away context decides before any OpenGL widget is created."""

    def run_probe(self, ctx_class, backend="glx", surface_valid=True, env=None, modules_error=None):
        env = {} if env is None else env
        loader = mock.Mock(side_effect=modules_error) if modules_error else mock.Mock()
        with mock.patch.object(view_widget, "QOpenGLContext", ctx_class), \
                mock.patch.object(view_widget, "QOffscreenSurface",
                                  lambda: FakeSurface(surface_valid)), \
                mock.patch.object(view_widget, "current_context_backend", return_value=backend), \
                mock.patch.object(view_widget, "load_gl_modules", loader), \
                mock.patch.dict(os.environ, env, clear=False):
            if "PYOPENGL_PLATFORM" not in env:
                os.environ.pop("PYOPENGL_PLATFORM", None)
            result = view_widget._run_probe("xcb")
            return result, os.environ.get("PYOPENGL_PLATFORM")

    def test_no_platform_context_is_reported(self):
        # QT_XCB_GL_INTEGRATION=none, or no GLX and no EGL driver
        self.assertEqual(self.run_probe(fake_context_class(create=False))[0], ("no_context", ""))
        self.assertEqual(self.run_probe(fake_context_class(valid=False))[0], ("no_context", ""))

    def test_context_that_cannot_be_made_current_is_reported(self):
        self.assertEqual(self.run_probe(fake_context_class(current=False))[0], ("make_current", ""))
        self.assertEqual(self.run_probe(fake_context_class(), surface_valid=False)[0],
                         ("make_current", ""))

    def test_opengl_es_is_reported(self):
        self.assertEqual(self.run_probe(fake_context_class(gles=True))[0], ("gles", ""))

    def test_old_opengl_is_reported_with_its_version(self):
        self.assertEqual(self.run_probe(fake_context_class(version=(1, 4)))[0], ("version", "1.4"))
        self.assertEqual(self.run_probe(fake_context_class(version=(1, 5)))[0], ("version", "1.5"))
        self.assertEqual(self.run_probe(fake_context_class(version=(2, 0)))[0][0], "")

    def test_context_is_released_after_every_probe(self):
        ctx = fake_context_class(version=(1, 4))
        self.run_probe(ctx)
        self.assertEqual(ctx.done, 1)

    def test_backend_of_the_real_context_is_used_for_pyopengl(self):
        # E-1: Qt fell back to EGL on an X server without GLX; PyOpenGL must follow
        for backend in ("glx", "egl"):
            result, platform = self.run_probe(fake_context_class(), backend=backend)
            self.assertEqual(result, ("", ""))
            self.assertEqual(platform, backend)

    def test_unknown_backend_and_user_value(self):
        self.assertIsNone(self.run_probe(fake_context_class(), backend=None)[1])
        result, platform = self.run_probe(fake_context_class(), backend="egl",
                                          env={"PYOPENGL_PLATFORM": "osmesa"})
        self.assertEqual(platform, "osmesa")

    def test_import_error_of_the_modules_is_reported(self):
        result, _ = self.run_probe(fake_context_class(), modules_error=ImportError("no libGL"))
        self.assertEqual(result, ("modules", "ImportError: no libGL"))

    def test_probe_never_raises_and_is_cached(self):
        view_widget._probe_cache.pop("xcb-test", None)
        with mock.patch.object(view_widget, "_run_probe", side_effect=OSError("x")) as run:
            self.assertEqual(probe_opengl("xcb-test"), ("modules", "OSError: x"))
            self.assertEqual(probe_opengl("XCB-TEST"), ("modules", "OSError: x"))
            self.assertEqual(run.call_count, 1)
        view_widget._probe_cache.pop("xcb-test", None)

    def test_offscreen_platform_is_a_platform_result(self):
        self.assertEqual(probe_opengl("offscreen"), ("platform", "offscreen"))

    def test_no_current_context_means_no_backend(self):
        self.assertIsNone(view_widget.current_context_backend())

    def test_descriptions_are_english_sentences(self):
        self.assertIn("1.4", describe_unavailable("version", "1.4"))
        self.assertIn("2.0", describe_unavailable("version", "1.4"))
        self.assertIn("GLX or EGL", describe_unavailable("no_context", ""))
        self.assertEqual(describe_unavailable("modules", "ImportError: x"), "ImportError: x")


class ColorTest(unittest.TestCase):
    def test_gradient_endpoints(self):
        lut = make_gradient([(0.0, (0, 0, 1)), (1.0, (1, 0, 0))])
        self.assertEqual(lut.shape, (256, 4))
        self.assertEqual(lut.dtype, np.float32)
        np.testing.assert_allclose(lut[0], [0, 0, 1, 1])
        np.testing.assert_allclose(lut[-1], [1, 0, 0, 1])

    def test_intensity_colors_shape_and_range(self):
        c = intensity_colors(np.array([0, 128, 255], dtype=np.uint8))
        self.assertEqual(c.shape, (3, 4))
        self.assertTrue(((c >= 0) & (c <= 1)).all())
        self.assertFalse(np.allclose(c[0], c[2]))

    def test_height_colors(self):
        c = height_colors(np.array([0.0, 1.0, 2.0], dtype=np.float32))
        self.assertEqual(c.shape, (3, 4))
        self.assertFalse(np.allclose(c[0], c[2]))
        flat = height_colors(np.array([1.0, 1.0], dtype=np.float32))  # no height range
        np.testing.assert_allclose(flat[0], flat[1])
        self.assertEqual(height_colors(np.empty(0, dtype=np.float32)).shape, (0, 4))


class PoseMatrixTest(unittest.TestCase):
    def test_identity_with_translation(self):
        m = pose_matrix((1, 2, 3), (0, 0, 0, 1))
        np.testing.assert_allclose(m[:3, :3], np.eye(3), atol=1e-12)
        np.testing.assert_allclose(m[:3, 3], [1, 2, 3])
        np.testing.assert_allclose(m[3], [0, 0, 0, 1])

    def test_rotation_90_degrees_about_z(self):
        s = np.sqrt(0.5)
        m = pose_matrix((0, 0, 0), (0, 0, s, s))
        np.testing.assert_allclose(m[:3, :3] @ [1, 0, 0], [0, 1, 0], atol=1e-12)
        np.testing.assert_allclose(m[:3, :3] @ [0, 1, 0], [-1, 0, 0], atol=1e-12)

    def test_rotation_is_orthonormal(self):
        q = np.array([0.1, -0.4, 0.3, 0.8])
        q /= np.linalg.norm(q)
        r = pose_matrix((0, 0, 0), tuple(q))[:3, :3]
        np.testing.assert_allclose(r @ r.T, np.eye(3), atol=1e-12)
        self.assertAlmostEqual(float(np.linalg.det(r)), 1.0)


if __name__ == "__main__":
    unittest.main()
