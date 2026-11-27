from datetime import date
from typing import Optional, List
from pydantic import BaseModel, Field, field_validator

# Модель для проверки данных при регистрации пользователя
class UserRegister(BaseModel):
    username: str = Field(..., min_length=3, max_length=50) # Имя от 3 до 50 символов
    password: str = Field(..., min_length=4, max_length=100) # Пароль от 4 символов
    role: str = Field(default="member", pattern="^(admin|member)$") # Роль: строго admin или member

# Модель для проверки данных при входе в систему
class UserLogin(BaseModel):
    username: str # Имя пользователя
    password: str # Пароль

# Модель ответа сервера при успешном входе
class TokenResponse(BaseModel):
    access_token: str # Секретный токен для доступа
    token_type: str = "bearer" # Тип токена
    username: str # Имя пользователя
    role: str # Его роль
    user_id: int # ID пользователя

# Модель для создания тренировочной группы
class GroupCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=100) # Название группы
    description: Optional[str] = "" # Описание (необязательно)

# Базовая модель спортивной активности (для валидации)
class ActivityBase(BaseModel):
    sport_type: str = Field(..., min_length=2, max_length=50) # Вид спорта
    activity_date: date # Дата тренировки
    duration_min: float = Field(..., gt=0, le=1440) # Время в минутах (от 0 до 1440)
    distance_km: float = Field(..., ge=0, le=1000) # Дистанция в км
    calories: int = Field(..., ge=0, le=20000) # Калории
    avg_heart_rate: Optional[int] = Field(None, ge=30, le=240) # Средний пульс
    group_id: Optional[int] = None # ID группы
    notes: Optional[str] = "" # Заметка

    # Валидатор: автоматически убирает пробелы и делает первую букву заглавной
    @field_validator("sport_type")
    @classmethod
    def normalize_sport(cls, v: str) -> str:
        return v.strip().capitalize()

# Модель для создания активности (админ может указать user_id)
class ActivityCreate(ActivityBase):
    user_id: Optional[int] = None

# Модель для обновления активности
class ActivityUpdate(ActivityBase):
    pass

# Модель ответа клиенту (с посчитанной средней скоростью и именами)
class ActivityResponse(ActivityBase):
    id: int
    user_id: int
    username: Optional[str] = None
    group_name: Optional[str] = None
    avg_speed_kmh: float

# Модели для отчета об ошибках при импорте CSV
class ImportErrorItem(BaseModel):
    row: int
    data: dict
    error: str

class ImportResult(BaseModel):
    imported_count: int
    failed_count: int
    errors: List[ImportErrorItem]