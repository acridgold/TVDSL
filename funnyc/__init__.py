"""Funny compiler: единый конвейер .funny -> JVM .class.

Пакет связывает ранее независимые этапы курса (Lexer/, Parser/, Semantics/, IR/)
в один CLI. Кодогенерация в JVM-байт-код находится в funnyc.jvm и не требует
javac: файлы .class собираются напрямую.
"""

__version__ = "1.0.0"
