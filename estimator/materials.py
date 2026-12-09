import math
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from .models import (CatalogMaterial, MaterialCatalog, RenovationRequest, DesignerEstimateRequest, MaterialItem, Estimate, EstimatorAgentResponse)

class MaterialCalculationError(ValueError):
    """Для отдельной позиции не хватает данных для расчёта."""


DEFAULT_CATALOG_PATH = Path(__file__).resolve().parent.parent / "renovateiq_materials.json"
LAMINATE_ID = "laminat_32_klassa_8_mm"
LINOLEUM_ID = "linoleum_bytovoy_klass_22_23_shirina_3_3_5_m"
PARQUET_ID = "tarkett_salsa_camellia_parquet"


def load_material_catalog(path: str | Path = DEFAULT_CATALOG_PATH) -> MaterialCatalog:
    """Загружает и проверяет JSON-каталог."""
    catalog_text = Path(path).read_text(encoding="utf-8-sig")
    return MaterialCatalog.model_validate_json(catalog_text)


def find_material(catalog: MaterialCatalog, material_id: str) -> CatalogMaterial:
    for material in catalog.materials:
        if material.id == material_id:
            if material.price is None:
                raise MaterialCalculationError(f"Для «{material.name}» отсутствует цена.")
            if material.price.currency != "RUB":
                raise MaterialCalculationError(f"Цена «{material.name}» нужна в RUB.")
            return material

    raise MaterialCalculationError(f"В каталоге отсутствует материал {material_id}.")


def get_max_rate(material: CatalogMaterial, unit: str) -> Decimal:
    """Возвращает верхнюю границу единственной нормы в указанной единице."""
    rates = [rate for rate in material.consumption.rates if rate.unit == unit]
    if material.consumption.status != "specified" or len(rates) != 1:
        raise MaterialCalculationError(
            f"Для «{material.name}» нужна однозначная норма расхода в {unit}."
        )
    return rates[0].max


def make_material_item(
    material: CatalogMaterial,
    quantity: Decimal,
    required_quantity: Decimal,
    required_unit: str,
    *,
    reserve_percent: int = 0,
    package_count: int | None = None,
    roll_width_m: Decimal | None = None,
) -> MaterialItem:
    price = material.price
    if price is None:
        raise MaterialCalculationError(f"Для «{material.name}» отсутствует цена.")
    total_cost = (quantity * price.value).quantize(
        Decimal("0.01"),
        rounding=ROUND_HALF_UP,
    )

    return MaterialItem(
        name=material.name,
        quantity=float(quantity),
        unit=price.sale_unit,
        price_per_unit=float(price.value),
        total_cost=float(total_cost),
        catalog_material_id=material.id,
        required_quantity=float(required_quantity),
        required_unit=required_unit,
        reserve_percent=reserve_percent,
        package_size=float(material.package.quantity) if package_count is not None else None,
        package_count=package_count,
        package_inferred_from_name=material.package.inferred_from_name
        if package_count is not None else None,
        roll_width_m=roll_width_m,
        price_source=price.source_url or None,
        price_source_type="supplier_url" if price.source_url else None,
        price_date=price.as_of,
    )


def make_packaged_item(
    material: CatalogMaterial,
    required_quantity: Decimal,
    package_unit: str,
    sale_unit: str,
) -> MaterialItem:
    package = material.package
    if (
        package is None
        or package.unit != package_unit
        or material.price is None
        or material.price.sale_unit != sale_unit
    ):
        raise MaterialCalculationError(
            f"Для «{material.name}» нужна фасовка в {package_unit} "
            f"и цена за единицу продажи «{sale_unit}»."
        )

    package_count = math.ceil(required_quantity / package.quantity)
    return make_material_item(
        material, Decimal(package_count), required_quantity, package_unit,
        package_count=package_count,
    )


def calculate_laminate_item(
    request: RenovationRequest,
    catalog: MaterialCatalog,
) -> MaterialItem:
    material = find_material(catalog, LAMINATE_ID)
    if material.price.sale_unit != "м²":
        raise MaterialCalculationError("Для ламината нужна цена за м².")

    quantity = request.floor_area * Decimal("1.10")
    package_count = None
    if material.package is not None:
        if material.package.unit != "м²":
            raise MaterialCalculationError("Для ламината нужна площадь пачки в м².")
        package_count = math.ceil(quantity / material.package.quantity)
        quantity = package_count * material.package.quantity
    item = make_material_item(
        material, quantity, request.floor_area, "м²",
        reserve_percent=10, package_count=package_count,
    )
    if package_count is None:
        item.data_gaps.append("Площадь пачки ламината не указана. Цена рассчитана по площади с запасом.")
    return item


def calculate_parquet_item(request: RenovationRequest, catalog: MaterialCatalog) -> MaterialItem:
    material = find_material(catalog, PARQUET_ID)
    if not material.package or material.package.unit != "м²" or material.price.sale_unit != "упаковка":
        raise MaterialCalculationError("Для паркетной доски нужны площадь и цена упаковки.")
    count = math.ceil(request.floor_area * Decimal("1.10") / material.package.quantity)
    return make_material_item(
        material, Decimal(count), request.floor_area, "м²", reserve_percent=10, package_count=count,
    )


def calculate_linoleum_item(request: RenovationRequest, catalog: MaterialCatalog) -> MaterialItem:
    material = find_material(catalog, LINOLEUM_ID)
    if material.price.sale_unit != "м²":
        raise MaterialCalculationError("Для линолеума нужна цена за м².")
    sides = sorted((Decimal(str(request.length)), Decimal(str(request.width))))
    roll_width = Decimal("3.5")
    if sides[0] > roll_width:
        raise MaterialCalculationError("Комнату нельзя покрыть одним полотном шириной 3,5 м.")
    area = roll_width * sides[1]
    return make_material_item(
        material, area * Decimal("1.10"), area, "м²",
        reserve_percent=10, roll_width_m=roll_width,
    )


def calculate_underlay_item(request: RenovationRequest, catalog: MaterialCatalog) -> MaterialItem:
    material = find_material(catalog, "podlozhka_xps_listovaya_3_mm_10_m")
    return make_packaged_item(material, request.floor_area, "м²", "упак")


def calculate_baseboard_item(request: RenovationRequest, catalog: MaterialCatalog) -> MaterialItem:
    material = find_material(catalog, "plintus_napolnyy_pvkh_2_5_m")
    segments = request.baseboard_segments_m
    if not segments:
        raise MaterialCalculationError("Для плинтуса нужны длины участков без проёмов.")
    length = sum(segments)
    perimeter = 2 * (Decimal(str(request.length)) + Decimal(str(request.width)))
    if length > perimeter:
        raise MaterialCalculationError("Суммарная длина участков плинтуса превышает периметр.")
    if material.package is None or material.package.unit != "м" or material.price.sale_unit != "шт":
        raise MaterialCalculationError("Для плинтуса нужна длина планки в метрах и цена за штуку.")
    count = sum(math.ceil(segment / material.package.quantity) for segment in segments)
    return make_material_item(material, Decimal(count), length, "м", package_count=count)


def calculate_primer_item(
    request: RenovationRequest,
    catalog: MaterialCatalog,
) -> MaterialItem:
    material = find_material(catalog, "gruntovka_glubokogo_proniknoveniya_10_l")

    liters_per_m2 = get_max_rate(material, "л/м²")
    required_liters = request.wall_area * liters_per_m2
    return make_packaged_item(material, required_liters, "л", "канистра")


def calculate_putty_item(
    request: RenovationRequest,
    catalog: MaterialCatalog,
) -> MaterialItem:
    material = find_material(catalog, "shpaklevka_knauf_fugen_25_kg")

    consumption = material.consumption
    if (
        consumption.status != "specified"
        or len(consumption.rates) != 2
        or consumption.rates[1].unit != "кг/м²"
        or "0,8–1,0 кг/м² при сплошном шпаклевании слоем 1 мм"
        not in consumption.description
        or consumption.rates[1].min != Decimal("0.8")
        or consumption.rates[1].max != Decimal("1.0")
    ):
        raise MaterialCalculationError(
            "Уточни норму Fugen для сплошного шпаклевания слоем 1 мм."
        )

    required_kg = request.wall_area * consumption.rates[1].max
    return make_packaged_item(material, required_kg, "кг", "мешок")


def calculate_paint_item(
    request: RenovationRequest,
    catalog: MaterialCatalog,
) -> MaterialItem:
    material = find_material(catalog, "kraska_interernaya_dlya_sten_10_l")
    if request.wall_area == 0:
        return make_packaged_item(material, Decimal(0), "л", "ведро")

    density = request.paint_density_kg_per_l
    if density is None:
        raise MaterialCalculationError(
            "Укажи плотность интерьерной краски в кг/л. "
            "В каталоге расход в г/м², а объём ведра в литрах."
        )

    grams_per_m2 = get_max_rate(material, "г/м²")
    required_kg = request.wall_area * grams_per_m2 * request.paint_layers / 1000
    required_liters = required_kg / density
    return make_packaged_item(material, required_liters, "л", "ведро")


def run_estimator(
    request: DesignerEstimateRequest,
    catalog: MaterialCatalog,
) -> EstimatorAgentResponse:
    """Рассчитывает материалы по работам, указанным в запросе."""
    renovation = RenovationRequest(
        project_name=request.project_name,
        **request.room.model_dump(),
        budget=request.budget,
        work_types=request.work_types,
        baseboard_segments_m=request.baseboard_segments_m,
        paint_layers=request.paint_layers,
        paint_density_kg_per_l=request.paint_density_kg_per_l,
    )

    calculators = {
        "укладка ламината": calculate_laminate_item,
        "укладка линолеума": calculate_linoleum_item,
        "укладка паркетной доски": calculate_parquet_item,
        "укладка подложки": calculate_underlay_item,
        "монтаж плинтуса": calculate_baseboard_item,
        "грунтование стен": calculate_primer_item,
        "шпаклевание стен": calculate_putty_item,
        "покраска стен": calculate_paint_item,
    }

    materials: list[MaterialItem] = []
    unsupported_work_types: list[str] = []
    warnings: list[str] = []

    by_id = {material.id: material for material in catalog.materials}
    for work_type in renovation.work_types:
        calculator = calculators.get(work_type)
        if calculator is None:
            unsupported_work_types.append(work_type)
            continue

        try:
            item = calculator(renovation, catalog)
            item.work_type = work_type
            material = by_id[item.catalog_material_id]
            if item.price_source is None:
                if material.source is not None and catalog.source_file:
                    item.price_source = f"{catalog.source_file}, строка {material.source.line}"
                    item.price_source_type = "catalog_record"
                item.data_gaps.append("Проверяемая ссылка на прайс поставщика отсутствует.")
            if item.price_date is None:
                item.data_gaps.append("Дата цены отсутствует.")
            materials.append(item)
        except MaterialCalculationError as error:
            warnings.append(f"{work_type.capitalize()} — {error}")

    if not materials:
        return EstimatorAgentResponse(
            status="no_estimate",
            project_name=renovation.project_name,
            budget=renovation.budget,
            unsupported_work_types=unsupported_work_types,
            warnings=warnings,
            message="Нет позиций, которые удалось рассчитать.",
        )

    total_cost = sum(
        (Decimal(str(item.total_cost)) for item in materials),
        start=Decimal(0),
    )
    estimate = Estimate(
        project_name=renovation.project_name,
        floor_area=float(renovation.floor_area),
        wall_area=float(renovation.wall_area),
        materials=materials,
        total_cost=float(total_cost),
    )

    is_partial = bool(unsupported_work_types or warnings)
    budget_remaining = None
    if renovation.budget is not None and not is_partial:
        budget_remaining = float((Decimal(str(renovation.budget)) - total_cost).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))

    return EstimatorAgentResponse(
        status="partial" if is_partial else "ok",
        project_name=renovation.project_name,
        estimate=estimate,
        budget=renovation.budget,
        budget_remaining=budget_remaining,
        unsupported_work_types=unsupported_work_types,
        warnings=warnings,
        message="Сумма включает только указанные материалы. Работа мастеров, доставка и сопутствующие материалы не включены.",
    )
