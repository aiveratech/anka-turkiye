import unittest

from anka_api import ApiError, ApiResponse, HealthStatus, Route, Router


class ContractTests(unittest.TestCase):
    def test_success_response(self):
        response = ApiResponse(data={"status": "ok"}, request_id="req-1")
        self.assertEqual(response.data["status"], "ok")
        self.assertIsNone(response.error)

    def test_error_response_cannot_include_data(self):
        error = ApiError("invalid", "Invalid request", "req-2")
        with self.assertRaises(ValueError):
            ApiResponse(data={"secret": "value"}, request_id="req-2", error=error)

    def test_error_requires_request_id(self):
        with self.assertRaises(ValueError):
            ApiError("invalid", "Invalid request", " ")

    def test_health_status_values(self):
        self.assertEqual(HealthStatus.HEALTHY.value, "healthy")
        self.assertEqual(HealthStatus.DEGRADED.value, "degraded")


class RouterTests(unittest.TestCase):
    def test_register_and_resolve(self):
        router = Router([Route("get", "/health", "health_check")])
        route = router.resolve("GET", "/health")
        self.assertEqual(route.operation_id, "health_check")

    def test_duplicate_route_rejected(self):
        router = Router([Route("GET", "/health", "health_check")])
        with self.assertRaises(ValueError):
            router.register(Route("GET", "/health", "another_operation"))

    def test_invalid_method_and_path_rejected(self):
        with self.assertRaises(ValueError):
            Route("TRACE", "/health", "trace")
        with self.assertRaises(ValueError):
            Route("GET", "health", "health")

if __name__ == "__main__":
    unittest.main()
