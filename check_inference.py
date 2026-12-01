from app.deep_learning.inference import InferenceService

s = InferenceService()
ok = s.load("cnn_1d", "artifacts")
print("load:", ok)
print(s.status())
print(s.predict("' OR 1=1 --"))
print(s.predict("hello world"))
print(s.predict("admin' or '1'='1"))