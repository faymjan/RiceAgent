<template>
  <div class="sat-map-frame" :data-overlay-state="overlayState">
    <div ref="host" class="sat-map" role="application" aria-label="卫星 AOI 地图"></div>
    <div v-if="!modelValue && !overlay" class="sat-map-empty"><b>选择本次分析范围</b><span>绘制边界，或输入 GeoJSON 后定位 AOI</span><small v-if="tileFailed">底图暂不可用 · 边界编辑仍可用</small></div>
    <div class="sat-map-tools"><button type="button" :disabled="disabled" @click="draw('Polygon')">绘制多边形</button><button type="button" :disabled="disabled" @click="draw('Circle')">绘制矩形</button><button type="button" :disabled="disabled" @click="clear">清除 AOI</button><button type="button" @click="fit">定位范围</button></div>
    <p class="sat-map-caption">{{ drawing ? '单击绘制，双击结束；矩形拖拽框选' : modelValue ? 'AOI 已选择 · EPSG:4326' : overlay ? '实际产物预览 · EPSG:4326 地理范围' : '绘制 AOI，或在范围设置中粘贴 GeoJSON' }}<span v-if="tileFailed"> · 底图暂不可用，边界编辑仍可用</span></p>
  </div>
</template>
<script setup lang="ts">
import { ref,onMounted,onBeforeUnmount,watch } from 'vue'
import Map from 'ol/Map';import View from 'ol/View';import TileLayer from 'ol/layer/Tile';import OSM from 'ol/source/OSM'
import VectorLayer from 'ol/layer/Vector';import VectorSource from 'ol/source/Vector';import GeoJSON from 'ol/format/GeoJSON'
import Draw,{createBox} from 'ol/interaction/Draw';import ImageLayer from 'ol/layer/Image';import ImageStatic from 'ol/source/ImageStatic';import {fromLonLat,transformExtent} from 'ol/proj'
import {Fill,Stroke,Style} from 'ol/style';import 'ol/ol.css'
const props=defineProps<{modelValue:Record<string,unknown>|null;disabled?:boolean;overlay?:{url:string;bounds:number[]}|null}>()
const emit=defineEmits<{(e:'update:modelValue',value:Record<string,unknown>|null):void}>()
const overlayState=ref('none');const host=ref<HTMLElement>();const tileFailed=ref(false);const drawing=ref(false)
const source=new VectorSource();const format=new GeoJSON();let map:Map|undefined;let interaction:Draw|undefined;let image:ImageLayer<ImageStatic>|undefined;let observer:ResizeObserver|undefined
function render(){source.clear();if(props.modelValue){source.addFeatures(format.readFeatures({type:'Feature',geometry:props.modelValue},{featureProjection:'EPSG:3857'}));fit()}}
function fit(){if(!map)return;const extent=source.getExtent();if(source.getFeatures().length&&extent)map.getView().fit(extent,{padding:[80,50,70,50],maxZoom:18});else if(props.overlay)map.getView().fit(transformExtent(props.overlay.bounds,'EPSG:4326','EPSG:3857'),{padding:[70,50,70,50]})}
function stop(){if(interaction)map?.removeInteraction(interaction);interaction=undefined;drawing.value=false}
function draw(type:'Polygon'|'Circle'){stop();interaction=new Draw({type,freehand:type==='Circle',geometryFunction:type==='Circle'?createBox():undefined});interaction.on('drawend',event=>{emit('update:modelValue',format.writeGeometryObject(event.feature.getGeometry()!,{featureProjection:'EPSG:3857',dataProjection:'EPSG:4326'}) as unknown as Record<string,unknown>);setTimeout(stop,0)});map?.addInteraction(interaction);drawing.value=true}
function clear(){stop();emit('update:modelValue',null)}
function applyOverlay(){overlayState.value='none';if(image)map?.removeLayer(image);image=undefined;if(props.overlay){image=new ImageLayer({source:new ImageStatic({url:props.overlay.url,imageExtent:props.overlay.bounds,projection:'EPSG:4326',crossOrigin:'use-credentials'})});overlayState.value='loading';image.getSource()?.on('imageloadend',()=>overlayState.value='ready');image.getSource()?.on('imageloaderror',()=>overlayState.value='failed');map?.getLayers().insertAt(1,image);fit()}}
onMounted(()=>{const osm=new OSM();osm.on('tileloaderror',()=>tileFailed.value=true);map=new Map({target:host.value,layers:[new TileLayer({source:osm}),new VectorLayer({source,style:new Style({stroke:new Stroke({color:'#174d3d',width:3}),fill:new Fill({color:'rgba(50,130,93,.12)'})})})],view:new View({center:fromLonLat([119,33]),zoom:5})});observer=new ResizeObserver(()=>map?.updateSize());observer.observe(host.value!);render();applyOverlay()})
watch(()=>props.modelValue,render,{deep:true});watch(()=>props.overlay,applyOverlay,{deep:true});watch(()=>props.disabled,value=>{if(value)stop()})
onBeforeUnmount(()=>{observer?.disconnect();stop();map?.setTarget(undefined)})
</script>
<style scoped>
.sat-map-empty{position:absolute;left:50%;top:44%;transform:translate(-50%,-50%);display:grid;gap:9px;padding:20px;background:#fffffff0;text-align:center;border:1px solid #d5dfd3;border-radius:6px;color:#526c58;pointer-events:none;min-width:220px}.sat-map-empty b{font-size:15px}.sat-map-empty span,.sat-map-empty small{font-size:11px}.sat-map-frame{position:relative;min-height:580px;background:#e7ece7;height:100%}.sat-map{position:absolute;inset:0}.sat-map-tools{position:absolute;top:16px;left:50px;right:12px;display:flex;gap:5px;flex-wrap:wrap}.sat-map-tools button{background:#fff;border:1px solid #cdd6ce;border-radius:5px;padding:8px 10px;font-size:12px;color:#244639;box-shadow:0 2px 5px #0001}.sat-map-caption{position:absolute;bottom:10px;left:12px;right:12px;background:#fffffff0;padding:8px 10px;font-size:12px;color:#3e5448;border-radius:4px;margin:0;pointer-events:none}.sat-map-tools button:disabled{opacity:.5}@media(max-width:767px){.sat-map-frame{min-height:380px}.sat-map-tools{left:42px;top:10px}.sat-map-tools button{padding:7px;font-size:11px}}
</style>
